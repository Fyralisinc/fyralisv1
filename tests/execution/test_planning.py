"""Planning is durable guidance under the original authority and physical-call allowance."""

import pytest
from pydantic import ValidationError

from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep, WorkRunner
from fyralis.foundation import FrozenClock
from fyralis.tools import ToolRejected
from tests.execution.test_runner import Script, advance, frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, request, setup


def plan(version=1, *, keys=("finding",)):
    return WorkPlan(
        version=version,
        reason="Initial plan" if version == 1 else "Requester clarified the evidence requirement",
        steps=(
            WorkPlanStep(key="inspect", action="Read the exact finding and inspect feedback"),
            WorkPlanStep(
                key="verify", action="Verify original completion", depends_on=("inspect",)
            ),
        ),
        completion_keys=keys,
        unknowns=("Whether the source contains the required finding",),
    )


def test_initial_plan_and_step_binding_are_required_before_dispatch():
    dispatcher, state, _ = setup()
    model = Script(
        [
            WorkDecision(kind="invoke", invocation=request()),
            WorkDecision(kind="plan", plan=plan()),
            WorkDecision(kind="invoke", invocation=request(), step_key="invented"),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
                step_key="inspect",
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ]
    )
    runner = WorkRunner(dispatcher, model, clock=FrozenClock(NOW))
    value = advance(runner, frame(planning_required=True))
    assert not value.pending and not value.invocations and not state["calls"]
    assert "small plan" in value.messages[-1]
    value = advance(runner, value)
    assert value.plan_history == (plan(),) and value.tool_calls == 0
    value = advance(runner, value)
    assert "step_key" in value.messages[-1] and not state["calls"]
    value = advance(runner, value)
    assert len(state["calls"]) == 1 and value.active_step_key == "inspect"
    assert value.model_calls == 4 and value.tool_calls == 1
    assert advance(runner, value).status == "completed"


def test_plan_validation_and_original_completion_keys_cannot_be_redefined():
    with pytest.raises(ValidationError, match="preceding"):
        WorkPlan(
            version=1,
            reason="Cycle",
            steps=(WorkPlanStep(key="a", action="Inspect", depends_on=("a",)),),
            completion_keys=("finding",),
        )
    dispatcher, state, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script(
            [
                WorkDecision(kind="plan", plan=plan(keys=("easier",))),
                WorkDecision(kind="plan", plan=plan(version=2)),
                WorkDecision(kind="plan", plan=plan()),
            ]
        ),
        clock=FrozenClock(NOW),
    )
    original = frame(planning_required=True)
    value = advance(runner, original)
    assert not value.plan_history
    value = advance(runner, value)
    assert not value.plan_history
    value = advance(runner, value)
    assert value.request == original.request and value.plan_history == (plan(),)
    assert value.model_calls == 3 and not state["calls"]


def test_planning_spends_the_same_budget_and_cannot_bypass_dispatch_guard():
    dispatcher, state, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script([WorkDecision(kind="plan", plan=plan())]),
        clock=FrozenClock(NOW),
    )
    value = advance(runner, frame(planning_required=True, max_model_calls=1))
    assert value.model_calls == 1 and value.plan_history
    stopped = runner.reserve_model(P, value)
    assert stopped.status == "needs_attention" and not state["calls"]
    unplanned = frame(planning_required=True).model_copy(
        update={"status": "running", "phase": "tool_reserved", "pending": request()}
    )
    with pytest.raises(ToolRejected, match="small plan"):
        runner.dispatch(P, unplanned)


def test_native_restart_steer_replan_and_verified_completion(work_database):
    svc, _, _ = service(work_database, [WorkDecision(kind="plan", plan=plan())])
    req = frame(command_id="planned-restart", planning_required=True).request
    svc.submit(P, req)
    planned = svc.tick(P, req.command_id)
    assert planned.plan_history == (plan(),) and planned.model_calls == 1
    restarted, state, _ = service(
        work_database,
        [
            WorkDecision(kind="invoke", invocation=request(), step_key="inspect"),
            WorkDecision(kind="plan", plan=plan(version=2)),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
                step_key="inspect",
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ],
    )
    steered = restarted.control(
        P,
        req.command_id,
        command_id="clarify-procedure",
        expected_version=planned.version,
        kind="steer",
        message="Inspect the finding before completing",
    )
    assert steered.plan_needs_revision and steered.active_step_key is None
    blocked = restarted.tick(P, req.command_id)
    assert not state["calls"] and blocked.model_calls == 2
    revised = restarted.tick(P, req.command_id)
    assert len(revised.plan_history) == 2 and not revised.plan_needs_revision
    restarted.tick(P, req.command_id)
    done = restarted.tick(P, req.command_id)
    assert done.status == "completed" and done.model_calls == 5 and done.tool_calls == 1
    assert len(state["calls"]) == 1 and done.request == req
    assert restarted.read(P, req.command_id).plan_history == (plan(), plan(version=2))


def test_native_duplicate_plans_correct_to_action_and_completion_under_original_budget(
    work_database,
):
    svc, _, _ = service(
        work_database,
        [
            WorkDecision(kind="plan", plan=plan()),
            WorkDecision(kind="plan", plan=plan()),
            WorkDecision(kind="plan", plan=plan(version=2)),
        ],
    )
    req = frame(
        command_id="duplicate-plan-correction", planning_required=True, max_model_calls=5
    ).request
    svc.submit(P, req)
    initial = svc.tick(P, req.command_id)
    assert initial.plan_history == (plan(),) and initial.model_calls == 1
    duplicate = svc.tick(P, req.command_id)
    assert duplicate.plan_history == initial.plan_history and duplicate.model_calls == 2
    assert "already saved" in duplicate.messages[-1] and "kind=invoke" in duplicate.messages[-1]
    unnecessary = svc.tick(P, req.command_id)
    assert unnecessary.plan_history == initial.plan_history and unnecessary.model_calls == 3
    assert "already saved" in unnecessary.messages[-1] and unnecessary.tool_calls == 0
    restarted, state, model = service(
        work_database,
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="after-plan"),
                step_key="inspect",
            ),
            WorkDecision(kind="complete", evidence_commands=("after-plan",)),
        ],
    )
    invoked = restarted.tick(P, req.command_id)
    assert "already saved" in model.contexts[0].frame.messages[-1]
    assert invoked.active_step_key == "inspect" and invoked.tool_calls == 1
    completed = restarted.tick(P, req.command_id)
    assert completed.status == "completed" and completed.model_calls == 5
    assert completed.request == req and completed.plan_history == initial.plan_history
    assert len(state["calls"]) == 1


def test_after_a_step_replanning_preserves_version_and_completion_key_checks():
    dispatcher, state, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script(
            [
                WorkDecision(kind="plan", plan=plan()),
                WorkDecision(
                    kind="invoke",
                    invocation=request('{"resource_id":"F-1","count":2}', command="inspected"),
                    step_key="inspect",
                ),
                WorkDecision(kind="plan", plan=plan(version=3)),
                WorkDecision(kind="plan", plan=plan(version=2, keys=("easier",))),
                WorkDecision(kind="plan", plan=plan(version=2)),
                WorkDecision(kind="complete", evidence_commands=("inspected",)),
            ]
        ),
        clock=FrozenClock(NOW),
    )
    value = advance(runner, frame(planning_required=True, max_model_calls=6))
    value = advance(runner, value)
    assert value.active_step_key == "inspect" and len(state["calls"]) == 1
    value = advance(runner, value)
    assert value.plan_history == (plan(),) and "next version" in value.messages[-1]
    value = advance(runner, value)
    assert value.plan_history == (plan(),) and "original completion keys" in value.messages[-1]
    value = advance(runner, value)
    assert value.plan_history == (plan(), plan(version=2))
    assert value.active_step_key is None and not value.plan_needs_revision
    assert advance(runner, value).status == "completed"
