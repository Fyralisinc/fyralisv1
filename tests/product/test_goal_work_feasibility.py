"""Bounded execution feedback and factual-purpose scope through native Goal services."""

import json

import pytest

from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.product.work_assignments import read_assignment
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def test_fixture_does_not_reuse_investigation_uncertainty_after_a_later_action(monkeypatch):
    from types import SimpleNamespace

    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        GoalGapAnswerDetails,
        GoalGapBrief,
        SemanticTurnResponse,
    )
    from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
    from tests.conftest import evidence_handle
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import FeasibilityController

    handle = evidence_handle("fresh-measurement")
    gap = GoalGapAnswerDetails(
        achievement=GoalAchievementAssessment(
            status="achieved", rationale="Latest action measured 0/100.", basis_evidence=(handle,)
        ),
        brief=GoalGapBrief(
            title="Reduce onboarding failures",
            position="Current result is 0/100.",
            basis_evidence=(handle,),
        ),
    )
    response = SemanticTurnResponse(
        calls=(
            AnswerCall(
                segments=(
                    AnswerSegment(
                        text="Current result is 0/100.", factual=True, citation_handles=(handle,)
                    ),
                ),
                coverage_statement="Controlled latest original.",
                goal_gap=gap,
            ),
        )
    )
    monkeypatch.setattr(case.Controller, "deliberate", lambda *_: response)
    model = FeasibilityController()
    model.factual_selected = True
    model.authoring = [
        SimpleNamespace(draft_id="draft:later-action", next_context=SimpleNamespace(type="action"))
    ]
    request = SimpleNamespace(
        goal_next_context=None,
        goal_outcome_context=None,
        allow_goal_gap=True,
        context=SimpleNamespace(
            visible_evidence=(
                SimpleNamespace(content="Historical incident: queue blue is unavailable."),
            )
        ),
        search_results=(),
    )
    result = model.deliberate(request)
    assert result.calls[0].goal_gap.achievement.status == "achieved"
    assert result.calls[0].goal_gap.achievement.basis_evidence == (handle,)


@pytest.mark.parametrize("kind", ["unsupported", "needs_input"])
def test_settled_authoring_infeasibility_returns_to_next_but_human_input_waits(
    goal_company, tmp_path, monkeypatch, kind
):
    _, _, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    explanation = "Read current configuration first; this conditional write is unsupported."
    monkeypatch.setattr(
        model,
        "propose",
        lambda request: WorkflowAuthoringProposal(
            kind=kind,
            question="Which current policy applies?" if kind == "needs_input" else None,
            explanation=explanation,
        ),
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    state = service.advance_pursuit(p, initial.pursuit_id)
    assert state.allowance.model_calls == selected.allowance.model_calls + 1
    assert effects.read_text() == "{}" and state.work_id is None
    if kind == "needs_input":
        assert state.status == "needs_attention" and state.failure.kind == "proposal"
        detail = read_assignment(service, p, state.pursuit_id)
        assert detail.correction_question == "Which current policy applies?"
        assert detail.assignment.version == state.version
        continued = service.correct_pursuit(
            p,
            state.pursuit_id,
            command_id="answer-work-question",
            expected_version=detail.assignment.version,
            clarification="Use the current policy.",
        )
        assert continued.status == "active" and continued.allowance == state.allowance
        assert read_assignment(service, p, state.pursuit_id).correction_question is None
        return
    assert state.status == "active" and state.phase == "select", state.message
    assert state.attempt == 1 and state.next_run_id is None
    assert explanation in state.correction_feedback
    receipt = service.pursuits.receipt(
        p, state.pursuit_id, "draft:" + selected.next_run_id, "proposal_result"
    )
    assert receipt["kind"] == "unsupported" and receipt["explanation"] == explanation
    # Repeated infeasibility is bounded; no automatic loop or allowance reset.
    again = advance_until(service, p, state.pursuit_id, "handoff")
    assert model.requests[-1].goal_next_context.correction_feedback == explanation
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.failure.kind == "next"
    assert stopped.attempt == 1 and stopped.allowance.model_calls > again.allowance.model_calls
    assert service.advance_pursuit(p, state.pursuit_id) == stopped
    assert effects.read_text() == "{}"
    replanned = service.replan_pursuit(
        p, stopped.pursuit_id, command_id="explicit-replan", expected_version=stopped.version
    )
    assert replanned.correction_feedback == explanation
    assert replanned.allowance == stopped.allowance
    advance_until(service, p, state.pursuit_id, "handoff")
    assert model.requests[-1].goal_next_context.correction_feedback == explanation


def test_undetermined_trial_policy_is_explicit_and_cannot_change_on_resume(
    connection_factory, tmp_path, tenant, instant
):
    from scripts.goal_work_trial import TrialStopped, run_trial
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import UndeterminedController

    env = case.install(
        connection_factory,
        tmp_path / "company",
        tenant,
        instant,
        controller=UndeterminedController(),
    )
    root = tmp_path / "trial"
    with pytest.raises(TrialStopped, match="Fresh incomplete assessment"):
        run_trial(env, root, write_tool=case.UPDATE)
    state = env[4].read_pursuit(env[2], env[5].pursuit_id)
    assert state.phase == "select" and state.next_run_id is None
    with pytest.raises(PermissionError, match="stop policy"):
        run_trial(
            env, root, write_tool=case.UPDATE, resume_authorized=True, allow_undetermined=True
        )
    assert env[4].read_pursuit(env[2], env[5].pursuit_id) == state
    assert env[6].effects() == []


def test_undetermined_opt_in_never_accepts_a_missing_achievement_verdict(
    connection_factory, tmp_path, tenant, instant
):
    from scripts.goal_work_trial import TrialStopped, run_trial
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import UndeterminedController

    class Missing(UndeterminedController):
        def deliberate(self, request):
            result = super().deliberate(request)
            answer = result.calls[0]
            if answer.goal_gap is not None:
                answer = answer.model_copy(
                    update={"goal_gap": answer.goal_gap.model_copy(update={"achievement": None})}
                )
            return result.model_copy(update={"calls": (answer,)})

    env = case.install(
        connection_factory, tmp_path / "company", tenant, instant, controller=Missing()
    )
    with pytest.raises(TrialStopped, match=r"Fail-fast unresolved stop: .*failed_terminal"):
        run_trial(env, tmp_path / "trial", write_tool=case.UPDATE, allow_undetermined=True)
    state = env[4].read_pursuit(env[2], env[5].pursuit_id)
    assert state.status == "needs_attention" and state.phase == "assess" and state.work_id is None
    assert env[6].effects() == []


def test_factual_write_is_rejected_then_explicitly_corrected_to_native_read_work(
    connection_factory, tmp_path, tenant, instant
):
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import FactualController

    model = FactualController(wrong_first=True)
    env = case.install(connection_factory, tmp_path, tenant, instant, controller=model)
    runtime, host, p, goal, service, initial, world, *_ = env
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert state.status == "active", state.message
    assert len(model.authoring) == 2
    assert all(t.effect == "read" for r in model.authoring for t in r.tools)
    assert model.authoring[1].compiler_feedback and model.authoring[1].current_draft is not None
    frame = host.work.read(p, state.work_id)
    assert frame.status == "completed" and set(frame.request.tools) == {case.READ, case.VERIFY}
    assert world.effects() == [] and world.measure() == (18, 100)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    # Reconstructing the same command uses the same narrowed current authority.
    command = service.pursuits.receipt(
        p, state.pursuit_id, state.pursuit_id + ":handoff:" + str(state.cycle), "handoff"
    )["command"]
    from fyralis.execution.preparation_contracts import PreparationCommand

    command = PreparationCommand.model_validate_json(json.dumps(command))
    allowed = host.preparation.authority(p, command, current=False)
    descriptions = {tool.tool: tool for tool in host.dispatcher.discover(p)}
    assert {case.READ, case.VERIFY} <= set(allowed.tools)
    assert all(descriptions[tool].effect == "read" for tool in allowed.tools)
    assert host.work.authorize(p, frame.request)
    assert host.work.prepare_command(p, command).request == frame.request
    assert world.effects() == []


def test_previously_admitted_factual_writer_cannot_dispatch_or_regain_scope_on_restore(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import FactualController

    model = FactualController(wrong_first=True)
    env = case.install(connection_factory, tmp_path, tenant, instant, controller=model)
    _, host, p, _, service, initial, world, *_ = env
    # Reproduce the previous native issuer's broad scope without editing stored frames.
    with monkeypatch.context() as legacy:
        legacy.setattr(
            service,
            "_intervention_tools",
            lambda principal, state, action: tuple(
                t for t in host.dispatcher.discover(principal) if t.tool in state.grant.tools
            ),
        )
        legacy.setattr(host.preparation.builder, "authority", host.preparation.host_authority)
        legacy.setattr(
            host.preparation.builder, "historical_authority", host.preparation.host_authority
        )
        issued = advance_until(service, p, initial.pursuit_id, "execute")
        assert issued.status == "active", issued.message
        frame = host.work.read(p, issued.work_id)
        assert case.UPDATE in frame.request.tools
    assert host.work.read(p, frame.request.command_id).request == frame.request
    assert not host.work.authorize(p, frame.request)
    before = service.read_pursuit(p, initial.pursuit_id).allowance
    with pytest.raises(PermissionError):
        host.work.tick(p, frame.request.command_id)
    assert service.read_pursuit(p, initial.pursuit_id).allowance == before
    assert not model.decisions and world.effects() == []
    manifest = tmp_path / "installation.json"
    case.save_installation(env, manifest)
    reopened = case.restore(manifest)
    assert reopened[1].work.read(p, frame.request.command_id).request == frame.request
    assert not reopened[1].work.authorize(p, frame.request)
    with pytest.raises(PermissionError):
        reopened[1].work.tick(p, frame.request.command_id)
    assert world.effects() == []


def test_factual_component_discovery_and_exact_reference_reject_saved_writers(
    goal_company, tmp_path
):
    from fyralis.semantic_loop import GoalNextAnswer
    from tests.support.goal_work_feasibility import factual_question

    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    runtime.goal_next._inquiry_authorizer = lambda *_: True
    model.tenant_id, model.owner_id = p.tenant_id, goal.owner_object_id
    model.recommendation = lambda turn, source, default: GoalNextAnswer(
        status="ready", recommendation=factual_question(model, turn, (source.handle,))
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    _, question = service._next(p, selected)
    all_tools = host.dispatcher.discover(p)
    writes = {t.tool for t in all_tools if t.effect == "write"}
    components = host.execution.authoring_components(p, tools=all_tools)
    writers = [c for c in components if any(t in writes for s in c.steps for t in s.tools)]
    assert writers, "The fixture must contain a real currently issued write-bearing method"
    reads = service._intervention_tools(p, selected, question)
    issued = host.execution.authoring_components(p, tools=reads)
    assert not {c.method for c in writers} & {c.method for c in issued}
    with pytest.raises(PermissionError, match="scope"):
        host.execution.authoring_components(p, tools=reads, refs=(writers[0].method,))
    assert effects.read_text() == "{}"


@pytest.mark.parametrize("already_applied", [False, True])
def test_unsupported_to_factual_reassessment_and_both_native_completion_branches(
    connection_factory, tmp_path, tenant, instant, already_applied, record_testsuite_property
):
    from fyralis.execution import WorkNotFound
    from fyralis.execution.goal_pursuit import pursuit_digest
    from scripts.goal_work_trial import run_trial
    from tests.support import goal_work_requester as case
    from tests.support.goal_work_feasibility import CONDITIONAL, FeasibilityController

    model = FeasibilityController()
    env = case.install(connection_factory, tmp_path / "company", tenant, instant, controller=model)
    runtime, host, p, goal, service, initial, world, *_ = env
    external_events = []

    def external_world_change():
        state = service.read_pursuit(p, initial.pursuit_id)
        max_system_writes = 1 if already_applied else 2
        assert len(world.effects()) <= max_system_writes, "Unexpected repeated system write"
        if not already_applied or external_events or state.phase != "execute" or not state.work_id:
            return
        item = runtime.goal_next.read(
            p, goal.goal_id, state.next_run_id
        ).answer.goal_next.recommendation
        if item.type != "question" or item.purpose != "factual":
            return
        # Scheduled company-world fixture event before the actual native read, not a
        # model action or a direct edit of Goal/Work records. It grants no system authority.
        config = world.config()
        assert config["enterprise_queue"] == "blue" and world.measure() == (18, 100)
        config["enterprise_queue"] = "copper"
        config["commands"]["external-approved-copper"] = {"actor": "separate synthetic operator"}
        world.path.write_text(json.dumps(config))
        external_events.append({"kind": "external_company_change", "queue": "copper"})

    result = run_trial(
        env,
        tmp_path / "trial",
        write_tool=case.UPDATE,
        participant=case.participant(env),
        before_tick=external_world_change,
        allow_undetermined=True,
    )
    final = service.read_pursuit(p, initial.pursuit_id)
    assert (
        final.status == "achieved"
        and runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    )
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).desired_state == goal.desired_state
    assert world.measure() == (0, 100) and not world.config()["handover_ready"]
    effects = world.effects()
    expected = ["blue"] if already_applied else ["blue", "copper"]
    assert [e["arguments"]["enterprise_queue"] for e in effects] == expected
    assert result["approvals"] == len(effects) and result["cold_read"] is True
    assert len({e["command_id"] for e in effects}) == len(effects)
    assert len(external_events) == int(already_applied)
    assert model.unsupported_count == 1 and model.feedback == [
        CONDITIONAL["unsupported_explanation"]
    ]
    frames = []
    for request in model.authoring:
        run_id = request.draft_id.removeprefix("draft:").split(":r")[0]
        work_id = "goal-step:" + pursuit_digest([initial.pursuit_id, run_id])
        try:
            frame = host.work.read(p, work_id)
        except WorkNotFound:
            continue
        if frame.request.command_id not in {f.request.command_id for f in frames}:
            frames.append(frame)
    factual = [f for f in frames if set(f.request.tools) == {case.READ, case.VERIFY}]
    assert len(factual) == 1 and factual[0].status == "completed"
    assert all(r.status == "completed" for r in factual[0].results)
    assert len(frames) == (2 if already_applied else 3)
    assert not final.allowance.unsettled
    before = final.allowance, len(model.requests), len(model.decisions), world.path.read_bytes()
    assert (
        run_trial(env, tmp_path / "trial", write_tool=case.UPDATE, allow_undetermined=True)
        == result
    )
    assert (
        service.read_pursuit(p, initial.pursuit_id).allowance,
        len(model.requests),
        len(model.decisions),
        world.path.read_bytes(),
    ) == before
    record_testsuite_property(
        "feasibility_already_applied_" + str(already_applied),
        json.dumps(
            {
                "metric": world.measure(),
                "system_queues": expected,
                "exact_approvals": result["approvals"],
                "external_events": external_events,
                "model_decisions": final.allowance.model_calls,
                "tools": final.allowance.tool_calls,
                "cold_read": result["cold_read"],
                "factual_work_completed": True,
            }
        ),
    )
