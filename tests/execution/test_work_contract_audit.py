"""Closed identity, canonical selectors and honest reservation boundaries."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from fyralis.execution import CompletionCheck, WorkDecision, WorkPlan, WorkPlanStep, WorkRunner
from fyralis.execution.context import build_work_context
from fyralis.execution.preparation_contracts import BoundStep
from fyralis.execution.runner import completion_satisfied
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
from tests.execution.test_runner import Script, advance, frame
from tests.tools.test_dispatch import NOW, REF, request, setup

ISSUED = "step:" + "a" * 32


def bound_frame(**changes):
    return frame(
        planning_required=True,
        step_bindings=(
            BoundStep(
                capability_id="review",
                capability_version=1,
                local_step_key="inspect",
                key=ISSUED,
                tools=(REF,),
            ),
        ),
        **changes,
    )


def proposal(key):
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=1,
            reason="Inspect exact source",
            steps=(WorkPlanStep(key=key, action="Read exact finding"),),
            completion_keys=("finding",),
            unknowns=(),
        ),
    )


def test_bound_identity_is_in_the_actual_emitted_provider_schema():
    def transport(command, prompt, workspace, timeout):
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        from tests.support.work_decision_wire import work_wire

        choice = next(
            item
            for item in schema["properties"]["decision"]["anyOf"]
            if item["properties"]["kind"]["const"] == "plan"
        )
        properties = choice["properties"]["plan"]["properties"]
        assert properties["steps"]["items"]["properties"]["key"]["enum"] == [ISSUED]
        assert properties["steps"]["items"]["properties"]["depends_on"]["items"]["enum"] == [ISSUED]
        assert "completion_keys" not in properties and "version" not in properties
        (workspace / "company-work-response.json").write_text(
            json.dumps(work_wire(proposal(ISSUED)))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    model = CodexWorkModel(CodexCliConfig(), runner=transport)
    result = model.next(build_work_context(bound_frame(), ()))
    assert result.plan.steps[0].key == ISSUED
    assert result.plan.version == 1 and result.plan.completion_keys == ("finding",)


def test_bad_alias_corrects_to_issued_identity_and_executes_the_original_request():
    dispatcher, state, _ = setup()

    class Model(Script):
        def next(self, context):
            if len(self.contexts) == 1:
                assert ISSUED in context.frame.messages[-1]
                assert "step" in context.frame.messages[-1].lower()
            return super().next(context)

    model = Model(
        [
            proposal("inspect"),
            proposal(ISSUED),
            WorkDecision(
                kind="invoke",
                step_key=ISSUED,
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ]
    )
    runner = WorkRunner(dispatcher, model, clock=FrozenClock(NOW))
    original = bound_frame(max_model_calls=4)
    current = advance(runner, original)
    assert not current.plan_history and not state["calls"]
    for _ in range(3):
        current = advance(runner, current)
    assert current.status == "completed" and current.request == original.request
    assert current.model_calls == 4 and current.tool_calls == 1 and len(state["calls"]) == 1


@pytest.mark.parametrize("index", ["-1", "01", "+1", " 1"])
def test_noncanonical_array_selector_cannot_satisfy_completion(index):
    dispatcher, _, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script([WorkDecision(kind="invoke", invocation=request(command="r"))]),
        clock=FrozenClock(NOW),
    )
    current = advance(runner, frame())
    result = current.results[0].model_copy(update={"data_json": '{"rows":[0,7]}'})
    check = CompletionCheck(
        key="finding",
        description="Exact second row",
        tool=REF,
        pointer="/rows/" + index,
        equals_json="7",
    )
    req = current.request.model_copy(update={"checks": (check,)})
    current = current.model_copy(update={"request": req, "results": (result,)})
    assert not completion_satisfied(current, (result.command_id,))
    req = req.model_copy(update={"checks": (check.model_copy(update={"pointer": "/rows/1"}),)})
    assert completion_satisfied(current.model_copy(update={"request": req}), (result.command_id,))


def test_refused_work_inspection_does_not_consume_pursuit_tool_allowance():
    dispatcher, _, _ = setup()
    charges = []
    allowance = SimpleNamespace(
        model_limit=8,
        tool_limit=8,
        model_calls=0,
        tool_calls=0,
        deadline=frame().request.deadline,
        unsettled=(),
    )
    scope = PursuitDispatch(
        "native-budget",
        lambda key, kind: charges.append(kind),
        lambda key, known: None,
        lambda: allowance,
        True,
    )
    model = Script(
        [
            WorkDecision.model_validate_json(
                json.dumps(
                    {"kind": "inspect", "inspection": {"mode": "list", "collection": "inputs"}}
                )
            )
        ]
    )
    with pursuit_dispatch(scope):
        current = advance(
            WorkRunner(dispatcher, model, clock=FrozenClock(NOW)), frame(max_tool_calls=0)
        )
    assert current.status == "needs_attention" and current.tool_calls == 0
    assert charges == ["model"]
