"""Real native Goal driving and complete host reconstruction; scripted semantics only."""

import json
import subprocess
import sys

import pytest

from scripts.goal_work_trial import TrialStopped, run_trial
from tests.support import goal_work_requester as case


def test_full_installation_reconstructs_without_reset_or_reseed(
    connection_factory, tmp_path, tenant, instant
):
    env = case.install(connection_factory, tmp_path / "company", tenant, instant)
    _, _, p, _, service, initial, world, *_ = env
    before = service.read_pursuit(p, initial.pursuit_id).model_dump(mode="json")
    original = world.path.read_bytes()
    manifest = tmp_path / "installation.json"
    case.save_installation(env, manifest)
    code = """
import json,sys
from pathlib import Path
from tests.support import goal_work_requester as case
env=case.restore(Path(sys.argv[1]))
print(env[4].read_pursuit(env[2],env[5].pursuit_id).model_dump_json())
"""
    child = subprocess.run(
        [sys.executable, "-c", code, str(manifest)], capture_output=True, text=True, timeout=30
    )
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout) == before
    assert world.path.read_bytes() == original


@pytest.mark.parametrize("question_kind", ["goal_reply", "clarification"])
def test_runner_answers_goal_preparation_and_work_clarification_through_chat(
    connection_factory, tmp_path, tenant, instant, question_kind
):
    from datetime import timedelta

    from fyralis.execution import WorkDecision, WorkWait
    from fyralis.execution.preparation_contracts import BindingProposal

    class Asking(case.Controller):
        def __init__(self):
            super().__init__()
            self.asked = False

        def propose(self, request):
            proposal = super().propose(request)
            return (
                proposal.model_copy(update={"values": {"workspace": "missing"}})
                if question_kind == "goal_reply"
                else proposal
            )

        def bind(self, request):
            if not self.asked:
                self.asked = True
                return BindingProposal(
                    status="needs_input",
                    explanation="Workspace unresolved.",
                    question="Which authorized workspace should this use?",
                )
            assert "Use company-files." in request.feedback.message
            return BindingProposal(
                status="ready",
                values={"workspace": "company-files"},
                replaced_keys=("workspace",),
                explanation="Use the native participant answer.",
            )

        def next(self, context):
            frame = context.frame
            if (
                question_kind == "clarification"
                and frame.plan_history
                and not frame.results
                and not any(m.startswith("Requester reply:") for m in frame.messages)
            ):
                return WorkDecision(
                    kind="wait",
                    step_key=frame.request.step_bindings[0].key,
                    wait=WorkWait(
                        key="reviewer",
                        reason="human_decision",
                        question="Name the reviewer",
                        expires_at=instant + timedelta(minutes=10),
                    ),
                )
            return super().next(context)

    env = case.install(
        connection_factory,
        tmp_path / "company",
        tenant,
        instant,
        paired_healthy=True,
        controller=Asking(),
    )
    responses = []
    targets = []
    answer = case.participant(env)

    def respond(kind, item):
        if kind == question_kind:
            responses.append(kind)
            targets.append(item)
        return answer(kind, item)

    result = run_trial(env, tmp_path / "trial", write_tool=case.UPDATE, participant=respond)
    assert result["metrics"] == [18, 0] and responses == [question_kind]
    assert len(env[6].config()["commands"]) == 1
    # Finding a question is a read operation. A completed Goal must remain askable
    # without reauthorizing its now-closed execution admission.
    import asyncio

    from fyralis.product.ask import ProductAskHttpApp
    from fyralis.product.conversation import ProductConversation
    from tests.execution.test_conversation_controls import Feedback
    from tests.product.test_unified_ask import request as http_request
    from tests.product.test_work_context_ask import Answering

    answering = Answering()
    chat = ProductConversation(
        Feedback(), owners=frozenset(), goal_reader=lambda *a: None, work=env[1].work
    )
    app = ProductAskHttpApp(
        answering, work=env[1].work, conversation=chat, authenticate=lambda _: env[2]
    )
    before = env[4].read_pursuit(env[2], env[5].pursuit_id)
    status, response = asyncio.run(
        http_request(
            app,
            (),
            "/ask",
            "POST",
            {
                "question": "What happened with this Goal?",
                "message_text": "What happened with this Goal?",
                "goal_id": str(env[3].goal_id),
                "goal_version_id": str(env[3].version_id),
            },
        )
    )
    assert status == 200, response
    assert answering.requests[0].message_reply_target is None
    assert env[4].read_pursuit(env[2], env[5].pursuit_id) == before
    if question_kind == "goal_reply":
        service, p = env[4], env[2]
        achieved = service.read_pursuit(p, env[5].pursuit_id)
        target = targets[0]
        replay = service.reply_pursuit(
            p,
            target,
            command_id="participant:" + str(target.version),
            clarification="Use company-files.",
        )
        assert replay == achieved and replay.status == "achieved"


def test_runner_owner_choice_uses_named_decision_then_separate_action_approval(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.app.decisions import DecisionCommitRequest
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import DecisionOption, GoalNextQuestion
    from fyralis.semantic_loop.goal_next import GoalNextDecisionRequest

    class Choosing(case.Controller):
        def deliberate(self, request):
            result = super().deliberate(request)
            visible = [
                *request.context.visible_evidence,
                *(e for r in request.search_results for e in r.results.visible_evidence),
            ]
            if request.goal_next_context and not any(
                "native_goal_decision" in e.content for e in visible
            ):
                source = next(
                    e for e in visible if e.content.startswith("Synthetic onboarding measurement:")
                )
                owner = make_run_handle(
                    self.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(self.owner_id)
                )
                question = GoalNextQuestion(
                    purpose="owner_choice",
                    question="Which approved route should we use?",
                    rationale="An admitted owner choice.",
                    materiality="The answer selects the intervention.",
                    resolution_need="The exact authorized route choice.",
                    focus_objects=(owner,),
                    basis_evidence=(source.handle,),
                    novelty_reason="This choice is not recorded.",
                    decision_request=GoalNextDecisionRequest(
                        authority_binding_id="causal-bob",
                        required_scope="approval",
                        options=(
                            DecisionOption(option_id="blue", description="Approved blue route"),
                            DecisionOption(
                                option_id="revise", description="Revise the proposed route"
                            ),
                        ),
                    ),
                )
                answer = result.calls[0]
                result = result.model_copy(
                    update={
                        "calls": (
                            answer.model_copy(
                                update={
                                    "goal_next": answer.goal_next.model_copy(
                                        update={"recommendation": question}
                                    )
                                }
                            ),
                        )
                    }
                )
            return result

    env = case.install(
        connection_factory,
        tmp_path / "company",
        tenant,
        instant,
        paired_healthy=True,
        controller=Choosing(),
    )
    runtime, _, p, _, _, _, _, bob, _ = env
    choices = []

    def respond(kind, item):
        if kind == "owner_choice":
            decision = runtime.decision_service.get(p, item.destination_id)
            runtime.decision_service.commit(
                p,
                decision.decision_id,
                DecisionCommitRequest(
                    command_id="choose-current-blue",
                    expected_version=decision.version,
                    chosen_option_id="blue",
                ),
                actor_object_id=bob.object_id,
            )
            choices.append(decision.decision_id)
            return True
        return case.participant(env)(kind, item)

    result = run_trial(env, tmp_path / "trial", write_tool=case.UPDATE, participant=respond)
    assert result["metrics"] == [18, 0] and result["approvals"] == 1 and len(choices) == 1


def test_runner_external_report_uses_correlated_native_event_before_goal_reassessment(
    connection_factory, tmp_path, tenant, instant
):
    from dataclasses import replace
    from datetime import timedelta
    from unittest.mock import patch

    from fyralis.execution import WorkDecision, WorkInput, WorkWait
    from fyralis.execution.events import ExternalEvent, ExternalExpectation, WorkEventService
    from fyralis.foundation import Contract
    from fyralis.tools import canonical_json
    from fyralis.tools.reconciliation import ConfirmedReadback, UnknownReadback
    from tests.retrieval.conftest import commit_evidence

    class ReportReading(case.causal.Reading):
        resource_id: str
        native_id: str
        complete: bool

    class OperatorReport(Contract):
        source_work: str
        source_command: str
        connection_id: str
        actor_id: str
        native_request_id: str
        report: str

    world = []
    binding_type = case.incident.ToolBinding

    def provider_binding(*args, **kwargs):
        binding = binding_type(*args, **kwargs)
        if binding.ref != case.UPDATE:
            return binding
        invoke = binding.invoke

        def receipt(reading, ctx, arguments):
            return ReportReading.model_validate_json(
                canonical_json(
                    {
                        **reading.model_dump(mode="json"),
                        "resource_id": arguments.resource_id,
                        "native_id": ctx.command_id,
                        "complete": True,
                    }
                )
            )

        def submit(ctx, arguments):
            return receipt(invoke(ctx, arguments), ctx, arguments)

        def reconcile(ctx, arguments):
            if world[0].config()["commands"].get(ctx.command_id) != arguments.model_dump(
                mode="json"
            ):
                return UnknownReadback()
            return ConfirmedReadback(receipt(world[0].reading(), ctx, arguments))

        return replace(binding, output_type=ReportReading, invoke=submit, reconcile=reconcile)

    class Waiting(case.Controller):
        def next(self, context):
            frame = context.frame
            outgoing = next(
                (r for r in frame.results if r.tool == case.UPDATE and r.status == "completed"),
                None,
            )
            if outgoing and not any(i.key.startswith("provider-reply:") for i in frame.inputs):
                return WorkDecision(
                    kind="wait",
                    step_key=frame.request.step_bindings[-1].key,
                    wait=WorkWait(
                        key="operator-report",
                        reason="external_event",
                        question=(
                            "Provide the operator report for this exact configuration request."
                        ),
                        originating_action_id=outgoing.command_id,
                        expires_at=instant + timedelta(minutes=20),
                    ),
                )
            return super().next(context)

    with patch.object(case.incident, "ToolBinding", provider_binding):
        env = case.install(
            connection_factory,
            tmp_path / "company",
            tenant,
            instant,
            paired_healthy=True,
            controller=Waiting(),
        )
    runtime, host, p, _, _, _, service_world, *_ = env
    world.append(service_world)
    previous_authorize, previous_current = host.work.authorize_input, host.work.input_is_current

    def report_origin(actor, frame, command_id):
        if actor != p or command_id in frame.invalidated_commands:
            return None
        try:
            outgoing = next(r for r in frame.results if r.command_id == command_id)
            if outgoing.tool != case.UPDATE or outgoing.status != "completed":
                return None
            invocation = next(i for i in frame.invocations if i.command_id == command_id)
            host.dispatcher.reauthorize(
                actor, invocation, resource_ids=frame.request.resource_ids, result=outgoing
            )
            origin = ReportReading.model_validate_json(outgoing.data_json)
            if (
                origin.complete
                and origin.native_id == command_id
                and any(
                    r.connection_id == host.connection_id
                    and r.resource_id == origin.resource_id
                    and r.role in {"target", "destination"}
                    for r in outgoing.resources
                )
            ):
                return origin
        except (PermissionError, ValueError, StopIteration):
            return None
        return None

    def resolve_report_wait(actor, frame, wait):
        return wait if report_origin(actor, frame, wait.originating_action_id) else None

    host.work.runner.resolve_external_wait = resolve_report_wait

    def authorize_report(actor, item):
        # The synthetic provider adapter admits one exact captured report, not arbitrary Evidence.
        evidence = runtime.evidence.get(actor.tenant_id, item.reference, actor)
        if (
            actor != p
            or evidence is None
            or item.kind != "evidence"
            or item.key != "provider-reply:" + str(evidence.evidence_id)
            or str(evidence.candidate.source_instance_id) != "synthetic-operator-report"
            or item.content_json != evidence.candidate.content
            or item.version != evidence.stable_payload_digest
            or item.access != evidence.candidate.access
        ):
            return False
        try:
            report = OperatorReport.model_validate_json(evidence.candidate.content)
            issued = host.work.store.read(actor, report.source_work)
            origin = report_origin(actor, issued, report.source_command)
            return (
                origin is not None
                and report.connection_id == host.connection_id
                and report.actor_id == "operator-mina"
                and report.native_request_id == origin.native_id
            )
        except (KeyError, ValueError):
            return False

    host.work.authorize_input = lambda actor, item: (
        authorize_report(actor, item)
        if item.key.startswith("provider-reply:")
        else previous_authorize(actor, item)
    )
    host.work.input_is_current = lambda actor, item: (
        authorize_report(actor, item)
        if item.key.startswith("provider-reply:")
        else previous_current(actor, item)
    )

    def authorize_expectation(actor, frame, expectation):
        origin = report_origin(actor, frame, expectation.originating_action_id)
        return (
            origin is not None
            and expectation.connection_id == host.connection_id
            and expectation.conversation_id == origin.resource_id
            and expectation.thread_id == expectation.native_request_id == origin.native_id
            and expectation.expected_actor_ids == frozenset({"operator-mina"})
        )

    events = WorkEventService(
        host.work,
        authorize_event=lambda actor, event: actor == p and event.actor_id == "operator-mina",
        authorize_expectation=authorize_expectation,
    )
    delivered = []

    def respond(kind, frame):
        if kind != "external_event":
            return case.participant(env)(kind, frame)
        assert resolve_report_wait(p, frame, frame.wait) == frame.wait
        assert (
            resolve_report_wait(
                p, frame, frame.wait.model_copy(update={"originating_action_id": "foreign-command"})
            )
            is None
        )
        outgoing = next(
            r for r in frame.results if r.command_id == frame.wait.originating_action_id
        )
        record = json.loads(outgoing.data_json)
        expectation = ExternalExpectation(
            expectation_id="operator-report",
            wait_key=frame.wait.key,
            originating_action_id=outgoing.command_id,
            connection_id=host.connection_id,
            conversation_id=record["resource_id"],
            thread_id=record["native_id"],
            native_request_id=record["native_id"],
            expected_actor_ids=frozenset({"operator-mina"}),
            expires_at=frame.wait.expires_at,
        )
        events.register(p, frame.request.command_id, expectation, expected_version=frame.version)
        report = OperatorReport(
            source_work=frame.request.command_id,
            source_command=outgoing.command_id,
            connection_id=host.connection_id,
            actor_id="operator-mina",
            native_request_id=record["native_id"],
            report="The exact configuration request completed.",
        )
        original = commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="synthetic-operator-report",
            item=outgoing.command_id,
            content=report.model_dump_json(),
        )
        event = ExternalEvent(
            connection_id=host.connection_id,
            native_event_id="operator-reply",
            actor_id="operator-mina",
            conversation_id=record["resource_id"],
            thread_id=record["native_id"],
            in_reply_to_id=record["native_id"],
            occurred_at=instant,
            received_at=instant,
            inputs=(
                WorkInput(
                    key="provider-reply:" + str(original.evidence_id),
                    kind="evidence",
                    reference=str(original.evidence_id),
                    version=original.stable_payload_digest,
                    access=original.candidate.access,
                    content_json=original.candidate.content,
                ),
            ),
        )
        with pytest.raises(PermissionError):
            events.ingest(p, event.model_copy(update={"actor_id": "someone-else"}))
        assert host.work.read(p, frame.request.command_id) == frame
        first = events.ingest(p, event)
        second = events.ingest(p, event)
        assert first.frame.status == "queued" and second.status == "delivered"
        assert host.work.read(p, frame.request.command_id).version == first.frame.version
        delivered.append(event.native_event_id)
        return True

    result = run_trial(env, tmp_path / "trial", write_tool=case.UPDATE, participant=respond)
    assert result["metrics"] == [18, 0] and delivered == ["operator-reply"]
    assert len(service_world.config()["commands"]) == 1


def test_captured_requester_wait_holds_then_fresh_host_completes_same_goal(
    connection_factory, tmp_path, tenant, instant
):
    env = case.install(connection_factory, tmp_path / "company", tenant, instant)
    _, host, p, goal, service, initial, world, _, _ = env
    trial = tmp_path / "trial"
    with pytest.raises(TrialStopped, match=r"requester_decision.*no synthetic"):
        run_trial(env, trial, write_tool=case.UPDATE)
    held = json.loads((trial / "checkpoint.json").read_text())
    assert held["metrics"] == [18, 18] and len(held["approvals"]) == 2
    state = service.read_pursuit(p, initial.pursuit_id)
    waiting = host.work.read(p, state.work_id)
    assert waiting.wait.decision is not None and waiting.pending.tool == case.UPDATE
    assert len(world.config()["commands"]) == 1 and world.measure() == (18, 100)
    installation = tmp_path / "installation.json"
    case.save_installation(env, installation)
    code = """
import json,sys
from pathlib import Path
from tests.support import goal_work_requester as case
from scripts.goal_work_trial import run_trial
env=case.restore(Path(sys.argv[1]))
state=env[4].read_pursuit(env[2],env[5].pursuit_id)
frame=env[1].work.read(env[2],state.work_id)
assert frame.status=='waiting' and frame.wait.decision is not None
result=run_trial(env,Path(sys.argv[2]),write_tool=case.UPDATE,resume_authorized=True,
    participant=case.participant(env))
print(json.dumps(result))
"""
    completed = subprocess.run(
        [sys.executable, "-c", code, str(installation), str(trial)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["metrics"] == [18, 18, 0] and result["approvals"] == 2
    assert result["pursuit_id"] == initial.pursuit_id and result["cold_read"]
    assert len(world.config()["commands"]) == 2 and len(world.effects()) == 2
    assert service.read_pursuit(p, initial.pursuit_id).status == "achieved"
    assert service.runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert host.work.store.read(p, state.work_id).version > waiting.version


@pytest.mark.parametrize("healthy,metrics", [(False, [18, 18, 0]), (True, [18, 0])])
def test_automated_reconciliation_and_first_fix_success_need_no_requester_gate(
    connection_factory, tmp_path, tenant, instant, healthy, metrics
):
    env = case.install(
        connection_factory,
        tmp_path / "company",
        tenant,
        instant,
        requester=False,
        paired_healthy=healthy,
    )
    result = run_trial(env, tmp_path / "trial", write_tool=case.UPDATE)
    assert result["metrics"] == metrics
    assert result["approvals"] == len(metrics) - 1
    case.incident.assert_terminal(env, result)
    _, host, p, _, _, _, world, *_ = env
    assert len(world.config()["commands"]) == len(metrics) - 1
    with host.connect() as c:
        ids = [r[0] for r in c.execute("SELECT work_id FROM tool_execution.work")]
    for work_id in ids:
        frame = host.work.read(p, work_id)
        assert not frame.request.decision_requirements and not frame.decision_receipts
        assert len(frame.request.checks) == 4


def test_full_host_recovers_committed_effect_without_a_second_write_or_charge(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    env = case.install(connection_factory, tmp_path / "company", tenant, instant)
    _, host, p, _, service, initial, world, *_ = env
    invoke = host.dispatcher.invoke
    lost = []

    def lose_response(principal, invocation, **kwargs):
        result = invoke(principal, invocation, **kwargs)
        if invocation.tool == case.UPDATE and not lost:
            lost.append(invocation.command_id)
            raise RuntimeError("Response lost after native action commit")
        return result

    monkeypatch.setattr(host.dispatcher, "invoke", lose_response)
    trial = tmp_path / "trial"
    with pytest.raises(TrialStopped, match="Fail-fast unresolved"):
        run_trial(env, trial, write_tool=case.UPDATE)
    stopped = service.read_pursuit(p, initial.pursuit_id)
    assert stopped.status == "needs_attention" and len(world.effects()) == 1
    pending = host.work.store.read(p, stopped.work_id)
    assert pending.pending.command_id == lost[0]
    installation = tmp_path / "installation.json"
    case.save_installation(env, installation)
    code = """
import json,sys
from pathlib import Path
from tests.support import goal_work_requester as case
from scripts.goal_work_trial import run_trial
env=case.restore(Path(sys.argv[1]))
_,host,p,_,service,initial,world,*_=env
state=service.read_pursuit(p,initial.pursuit_id)
before=state.allowance.model_dump(mode='json')
service.control_pursuit(p,state.pursuit_id,command_id='owner-recover-goal',
    expected_version=state.version,kind='resume')
frame=host.work.read(p,state.work_id)
host.work.control(p,state.work_id,command_id='owner-recover-work',
    expected_version=frame.version,kind='resume')
host.work.tick(p,state.work_id)
assert len(world.effects())==1
after=service.read_pursuit(p,state.pursuit_id).allowance.model_dump(mode='json')
assert before==after, (before,after)
result=run_trial(env,Path(sys.argv[2]),write_tool=case.UPDATE,resume_authorized=True,
    participant=case.participant(env))
assert len(world.effects())==2
print(json.dumps(result))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(installation), str(trial)],
        capture_output=True,
        text=True,
        timeout=360,  # Includes the full two-intervention SQL journey under the four-shard gate.
    )
    assert result.returncode == 0, result.stderr
    completed = json.loads(result.stdout)
    assert completed["metrics"] == [18, 18, 0] and completed["approvals"] == 2
    assert len(world.effects()) == len(world.config()["commands"]) == 2
