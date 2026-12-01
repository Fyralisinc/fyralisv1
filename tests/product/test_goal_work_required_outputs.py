import json
from dataclasses import replace
from datetime import timedelta

from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.semantic_loop.goal_next import GoalNextToolOutput
from fyralis.tools import ToolRef
from tests.support.goal_work_loop import APPLY, CHECK, advance_until, install_world

COVERAGE = ToolRef(tool_id="synthetic.read_current_coverage", version=1)


def install_read(runtime, host, p, goal, service):
    check = next(binding for binding in host.bindings if binding.ref == CHECK)
    coverage = replace(check, ref=COVERAGE, description="Read the authorized current coverage.")
    host.dispatcher.register(coverage)
    host.bindings += (coverage,)
    host.grant_local_tools(p, (p,), valid_until=host.clock.now() + timedelta(days=1))


def test_a_draft_cannot_drop_a_native_next_result(goal_company, tmp_path, monkeypatch):
    runtime, host, p, goal, service, initial, model, effects = install_world(
        goal_company,
        tmp_path,
        before_start=install_read,
    )

    def recommendation(turn, _, answer):
        assert any(
            t.tool_id == COVERAGE.tool_id and "done" in t.output_schema["properties"]
            for t in turn.goal_next_context.operations.tools
        )
        item = answer.recommendation.model_copy(
            update={
                "required_tool_outputs": (
                    GoalNextToolOutput(tool_id=COVERAGE.tool_id, version=1, pointer="/done"),
                )
            }
        )
        return answer.model_copy(update={"recommendation": item})

    model.recommendation = recommendation
    original = model.propose
    proposals = []

    def propose(request):
        answer = original(request)
        proposals.append(request)
        if len(proposals) == 1:
            assert not any(COVERAGE in step.tools for step in answer.draft.method.steps)
            return answer
        assert "synthetic.read_current_coverage" in "\n".join(request.compiler_feedback)
        assert json.loads(effects.read_text()) == {}
        draft = answer.draft.model_dump(mode="json")
        draft["digest"] = ""
        draft["method"]["steps"].insert(
            0,
            {
                "key": "coverage",
                "action": "Read current coverage.",
                "tools": [COVERAGE.model_dump()],
            },
        )
        draft["method"]["steps"][1]["depends_on"] = ["coverage"]
        return answer.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(json.dumps(draft))}
        )

    monkeypatch.setattr(model, "propose", propose)
    original_next = model.next

    def work(context):
        decision = original_next(context)
        if decision.invocation is not None and decision.invocation.tool == COVERAGE:
            return decision.model_copy(
                update={
                    "invocation": decision.invocation.model_copy(
                        update={"command_id": "read-current-coverage"}
                    )
                }
            )
        return decision

    monkeypatch.setattr(model, "next", work)
    observed = advance_until(service, p, initial.pursuit_id, "observe")
    assert observed.status == "active", observed.message
    frame = host.work.read(p, observed.work_id)
    actual = tuple(r.tool for r in frame.results)
    assert actual == (COVERAGE, APPLY, CHECK), (
        "Native Work executed without the required planning tool result",
        actual,
        len(proposals),
        len(json.loads(effects.read_text())),
    )
    assert len(proposals) == 2

    from fyralis.product.work_assignments import read_assignment
    from tests.retrieval.conftest import commit_evidence

    retest = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="observed-retest",
        content="Synthetic CRM original: conversion=26%; qualified population=100; independent retest.",
    )
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="observed-retest",
        evidence_ids=(retest.evidence_id,),
    )
    assert advance_until(service, p, initial.pursuit_id, "close").phase == "close"
    assert service.advance_pursuit(p, initial.pursuit_id).status == "achieved"
    detail = read_assignment(service, p, initial.pursuit_id)
    assert detail.assignment.assignment_id == initial.pursuit_id
    assert detail.assignment.status == "achieved"
    assert detail.observation.evidence_ids == (retest.evidence_id,)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"


def test_saved_method_must_offer_the_next_output(goal_company, tmp_path):
    _, _, principal, goal, service, initial, model, effects = install_world(
        goal_company,
        tmp_path,
        before_start=install_read,
    )
    saved = service.execution_options(principal, goal)[0]
    expected = []

    def choose(turn, _, answer):
        if not expected:
            expected.append(saved)
            item = answer.recommendation.model_copy(
                update={
                    "execution": saved,
                    "required_tool_outputs": (
                        GoalNextToolOutput(tool_id=COVERAGE.tool_id, version=1, pointer="/done"),
                    ),
                }
            )
            return answer.model_copy(update={"recommendation": item})
        feedback = turn.goal_next_context.correction_feedback
        assert "saved method cannot deliver required Next outputs" in feedback
        assert COVERAGE.tool_id in feedback
        assert json.loads(effects.read_text()) == {}
        return answer

    model.recommendation = choose
    state = advance_until(service, principal, initial.pursuit_id, "observe")
    assert state.status == "active" and state.work_id, state.message
    assert len(json.loads(effects.read_text())) == 1


def test_work_completion_preserves_current_required_result(goal_company, tmp_path, monkeypatch):
    _, host, principal, _, service, initial, model, _ = install_world(
        goal_company,
        tmp_path,
        before_start=install_read,
    )

    def choose(turn, _, answer):
        item = answer.recommendation.model_copy(
            update={
                "required_tool_outputs": (
                    GoalNextToolOutput(tool_id=COVERAGE.tool_id, version=1, pointer="/done"),
                )
            }
        )
        return answer.model_copy(update={"recommendation": item})

    model.recommendation = choose
    propose = model.propose

    def include_optional_read(request):
        answer = propose(request)
        draft = answer.draft.model_dump(mode="json")
        draft["digest"] = ""
        draft["method"]["steps"].append(
            {
                "key": "coverage",
                "action": "Read current coverage.",
                "tools": [COVERAGE.model_dump()],
            }
        )
        return answer.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(json.dumps(draft))}
        )

    monkeypatch.setattr(model, "propose", include_optional_read)
    next_decision = model.next

    def skip_at_first(context):
        from fyralis.execution import WorkDecision

        decision = next_decision(context)
        if decision.invocation is None or decision.invocation.tool != COVERAGE:
            return decision
        frame = context.frame
        if any("required Goal Next result" in message for message in frame.messages):
            return decision.model_copy(
                update={
                    "invocation": decision.invocation.model_copy(
                        update={"command_id": "read-current-coverage"}
                    )
                }
            )
        for ref in (APPLY, CHECK):
            if not any(r.tool == ref for r in frame.results):
                step = next(s.key for s in frame.request.step_bindings if ref in s.tools)
                return decision.model_copy(
                    update={
                        "step_key": step,
                        "invocation": decision.invocation.model_copy(
                            update={
                                "tool": ref,
                                "command_id": ref.tool_id,
                            }
                        ),
                    }
                )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(r.command_id for r in frame.results if r.tool == CHECK),
        )

    monkeypatch.setattr(model, "next", skip_at_first)
    try:
        state = advance_until(service, principal, initial.pursuit_id, "observe")
    except AssertionError as error:
        stopped = service.read_pursuit(principal, initial.pursuit_id)
        frame = host.work.read(principal, stopped.work_id)
        raise AssertionError(
            (frame.status, frame.messages[-4:], frame.plan_history[-1:])
        ) from error
    assert state.phase == "observe", state.message
    frame = host.work.read(principal, state.work_id)
    required = next((r for r in frame.results if r.tool == COVERAGE), None)
    assert required is not None, "The compiled producer was skipped and Work still completed."
    assert required.command_id in frame.completion_commands
