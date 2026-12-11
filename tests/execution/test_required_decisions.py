"""Required decisions bind exact original results and a guarded proposed action."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkConflict,
    WorkDecision,
    WorkFrame,
    WorkNotFound,
    WorkRunner,
    WorkService,
)
from fyralis.execution.contracts import WorkWait
from fyralis.execution.decisions import DecisionReply, DecisionRequirement, decision_prompt
from fyralis.execution.preparation_contracts import BoundStep
from fyralis.foundation import AccessLabel, Contract, FrozenClock, PrincipalId
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    PostgresActionExecutor,
    ToolDispatcher,
    ToolInvocation,
    ToolRef,
    ToolResource,
)
from fyralis.tools.reconciliation import ConfirmedReadback, UnknownReadback
from tests.execution.test_runner import Script, frame
from tests.execution.test_work import work_database as work_database
from tests.execution.test_work_authority import http
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, REF, Output, P, request, setup


def requirement():
    return DecisionRequirement(
        key="delivery",
        question="Send this exact checked report?",
        basis_steps=("prepare",),
        guarded_steps=("deliver",),
        expires_at=NOW + timedelta(minutes=30),
    )


def guarded_frame():
    d, _state, _binding = setup()
    result = d.invoke(P, request(command="original"))
    steps = tuple(
        BoundStep(key=k, local_step_key=k, capability_id="case", capability_version=1, tools=(REF,))
        for k in ("prepare", "deliver")
    )
    base = frame(step_bindings=steps, decision_requirements=(requirement(),))
    return base.model_copy(
        update={
            "results": (result,),
            "invocation_steps": {"original": "prepare", "delivery-action": "deliver"},
            "pending": request(command="delivery-action"),
            "active_step_key": "deliver",
            "phase": "tool_reserved",
        }
    )


def test_exact_result_and_action_pin_and_invalidation():
    saved = guarded_frame()
    prompt = decision_prompt(saved, requirement(), NOW)
    assert prompt is not None and prompt.result_commands == ("original",)
    assert decision_prompt(saved, requirement(), NOW) == prompt
    changed = saved.model_copy(
        update={
            "pending": request('{"resource_id":"private","count":1}', command="delivery-action")
        }
    )
    assert decision_prompt(changed, requirement(), NOW).basis_digest != prompt.basis_digest
    assert (
        decision_prompt(
            saved.model_copy(update={"invalidated_commands": ("original",)}), requirement(), NOW
        )
        is None
    )
    assert decision_prompt(saved, requirement(), NOW + timedelta(hours=1)) is None


def test_live_record_refresh_keeps_separate_before_and_after_steps():
    _dispatcher, state, binding = setup()
    dispatcher = ToolDispatcher(
        connections=lambda key: state["connection"],
        grants=lambda principal, ref: state["grant"],
        clock=FrozenClock(NOW),
    )
    dispatcher.register(replace(binding, recheck_before_write=True))
    runner = WorkRunner(dispatcher, Script([]), clock=FrozenClock(NOW))
    reads = tuple(request(command=key) for key in ("before", "after", "after-refresh"))
    current = frame().model_copy(
        update={
            "invocations": reads,
            "invocation_steps": {"before": "prepare", "after": "verify", "after-refresh": "verify"},
        }
    )
    for invocation in reads:
        current = runner.settle_tool_result(current, dispatcher.invoke(P, invocation))
    assert current.invalidated_commands == ("after",)
    assert [result.command_id for _, result in runner.live_observations(current)] == [
        "after-refresh"
    ]


DELIVER = ToolRef(tool_id="decision.delivery", version=1)
VERIFY = ToolRef(tool_id="decision.verify", version=1)


class DeliveryInput(Contract):
    resource_id: str
    text: str


def native(
    work_database,
    command,
    *,
    initial_text="report-v1",
    principal=P,
    deliveries=None,
    outcome=None,
    publication_receipts=None,
    live_read=False,
    max_tool_calls=12,
    lose_response=False,
    starts_with_unbound_approval=False,
):
    _d, state, reader = setup()
    source = {
        "text": initial_text,
        "delivered": [] if deliveries is None else deliveries,
        "reads": 0,
    }
    delivery_count = len(source["delivered"])

    def read(_ctx, _args):
        source["reads"] += 1
        return Output(text=source["text"])

    reader = replace(
        reader,
        invoke=read,
        output_is_current=None if live_read else lambda c, a, o: o.text == source["text"],
        recheck_before_write=live_read,
    )

    def send(ctx, args):
        source["delivered"].append(args.text)
        if publication_receipts is not None:
            publication_receipts[ctx.effect_token] = (args.resource_id, args.text)
        if lose_response:
            raise TimeoutError("The provider saved the delivery and lost the response")
        return Output(text=args.text)

    def readback(ctx, args):
        if publication_receipts.get(ctx.effect_token) != (args.resource_id, args.text):
            return UnknownReadback()
        return ConfirmedReadback(Output(text=args.text))

    delivery = replace(
        reader,
        ref=DELIVER,
        effect="write",
        input_type=DeliveryInput,
        invoke=send,
        output_is_current=None,
        recheck_before_write=False,
        effect_key=(lambda args: args.resource_id + ":CU-204:rollout-status")
        if publication_receipts is not None
        else None,
        reconcile=readback if publication_receipts is not None else None,
        resolve=lambda c, a: (
            ToolResource(
                connection_id="jira",
                resource_id=a.resource_id,
                role="target",
                label=AccessLabel(tenant_id=P.tenant_id),
            ),
        ),
    )
    verify = replace(
        reader,
        ref=VERIFY,
        invoke=lambda c, a: Output(
            text="verified" if source["delivered"] == [source["text"]] else "wrong"
        ),
        output_is_current=None,
        recheck_before_write=False,
    )
    grants = {
        r: state["grant"].model_copy(
            update={
                "tool": r,
                "effect": "write" if r == DELIVER else "read",
                "principal_id": principal.principal_id,
            }
        )
        for r in (REF, DELIVER, VERIFY)
    }
    d = ToolDispatcher(
        connections=lambda k: state["connection"],
        grants=lambda p, r: grants.get(r),
        effects=PostgresActionExecutor(work_database),
        clock=FrozenClock(NOW),
    )
    for b in (reader, delivery, verify):
        d.register(b)

    class Model:
        def next(self, context):
            f = context.frame
            reads = [
                r
                for r in f.results
                if r.tool == REF
                and r.status == "completed"
                and r.command_id not in f.invalidated_commands
            ]
            if not reads:
                return WorkDecision(
                    kind="invoke",
                    step_key="prepare",
                    invocation=request(command="prepare-" + str(len(f.results))),
                )
            if starts_with_unbound_approval and f.model_calls == 2:
                return WorkDecision(
                    kind="wait",
                    step_key="deliver",
                    wait=WorkWait(
                        key="model-wait",
                        reason="human_decision",
                        question="May I send the checked report?",
                        expires_at=NOW + timedelta(minutes=20),
                    ),
                )
            deliveries = [r for r in f.results if r.tool == DELIVER and r.status == "completed"]
            if not deliveries:
                return WorkDecision(
                    kind="invoke",
                    step_key="deliver",
                    invocation=ToolInvocation(
                        command_id=(
                            command + "-delivery-" if starts_with_unbound_approval else "delivery-"
                        )
                        + str(len(f.results)),
                        corrects_command_id=next(
                            (
                                r.command_id
                                for r in reversed(f.results)
                                if r.tool == DELIVER and r.status == "rejected"
                            ),
                            None,
                        ),
                        tool=DELIVER,
                        arguments_json=json.dumps(
                            {"resource_id": "F-1", "text": json.loads(reads[-1].data_json)["text"]}
                        ),
                    ),
                )
            proofs = [r for r in f.results if r.tool == VERIFY and r.status == "completed"]
            if not proofs:
                return WorkDecision(
                    kind="invoke",
                    step_key="verify",
                    invocation=ToolInvocation(
                        command_id="verify",
                        tool=VERIFY,
                        arguments_json='{"resource_id":"F-1","count":1}',
                    ),
                )
            return WorkDecision(kind="complete", evidence_commands=(proofs[-1].command_id,))

    model = Model()

    def reopen():
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(d, model, clock=FrozenClock(NOW)),
            authorize=lambda p, r: True,
        )

    svc = reopen()
    steps = tuple(
        BoundStep(key=k, local_step_key=k, capability_id="case", capability_version=1, tools=(r,))
        for k, r in (("prepare", REF), ("deliver", DELIVER), ("verify", VERIFY))
    )
    req = frame(
        command_id=command,
        tools=(REF, DELIVER, VERIFY),
        step_bindings=steps,
        decision_requirements=(requirement(),),
        resource_ids=frozenset({"F-1"}),
        max_model_calls=12,
        max_tool_calls=max_tool_calls,
        checks=(
            CompletionCheck(
                key="finding",
                description="Verify actual delivery against current source",
                tool=VERIFY,
                pointer="/text",
                equals_json='"verified"',
            ),
        ),
        **({"outcome": outcome} if outcome is not None else {}),
    ).request
    svc.submit(principal, req)
    svc.tick(principal, command)
    waiting = svc.tick(principal, command)
    if starts_with_unbound_approval:
        assert waiting.status == "running" and waiting.wait is None and waiting.pending is None
        assert len(source["delivered"]) == delivery_count
        waiting = reopen().tick(principal, command)
    assert waiting.status == "waiting" and waiting.wait.decision is not None
    assert len(source["delivered"]) == delivery_count
    return svc, reopen, waiting, source


def chat_answer(svc, work, *, command="approve", choice="approve", digest=None):
    if digest is not None:
        return answer(svc, work, command=command, choice=choice, digest=digest)
    from fyralis.semantic_loop.types import HumanReplyTarget, MessageInterpretation
    from tests.execution.test_conversation_controls import conversation, values

    target = HumanReplyTarget(
        kind="work",
        record_id=work.request.command_id,
        version=work.version,
        question_key=work.wait.key,
        question=work.wait.question,
        basis_digest=work.wait.decision.basis_digest,
    )
    message = "I approve this exact change." if choice == "approve" else "Revise this exact change."
    request, released = values(
        message,
        MessageInterpretation(
            work_control="reply",
            work_id=work.request.command_id,
            work_passage=message,
            work_decision_choice=choice,
        ),
        command=command,
        principal=P,
    )
    request = request.model_copy(update={"message_reply_target": target})
    result = conversation(svc).apply(request, released)
    if "work" not in result:
        raise WorkConflict(result.get("action_message", "The exact decision was not accepted"))
    return svc.read(P, work.request.command_id)


def answer(svc, work, *, command="approve", choice="approve", digest=None, principal=P):
    return svc.control(
        principal,
        work.request.command_id,
        command_id=command,
        expected_version=work.version,
        kind="reply",
        wait_key=work.wait.key,
        decision=DecisionReply(
            choice=choice, basis_digest=digest or work.wait.decision.basis_digest
        ),
    )


@pytest.mark.parametrize("starts_with_unbound_approval", [False, True])
def test_guarded_native_delivery_rejects_skip_then_accepts_and_replays_once(
    work_database,
    starts_with_unbound_approval,
):
    svc, reopen, waiting, source = native(
        work_database,
        f"required-delivery-{int(starts_with_unbound_approval)}",
        starts_with_unbound_approval=starts_with_unbound_approval,
    )
    raw = waiting.model_copy(update={"status": "running", "wait": None})
    blocked = svc.runner.dispatch(P, raw)
    assert blocked.status == "waiting" and not source["delivered"]
    app = ProductWorkHttpApp(svc, authenticate=lambda h: P)
    status, _ = http(app, "POST", "/work/tools/invoke", waiting.pending.model_dump())
    assert status == 422 and not source["delivered"]
    with pytest.raises(WorkConflict):
        svc.control(
            P,
            waiting.request.command_id,
            command_id="free-prose",
            expected_version=waiting.version,
            kind="reply",
            wait_key=waiting.wait.key,
            message="approved",
        )
    with pytest.raises(WorkConflict):
        answer(svc, waiting, command="stale", digest="0" * 64)
    with pytest.raises((PermissionError, WorkNotFound)):
        svc.control(
            P.model_copy(update={"principal_id": PrincipalId("someone-else")}),
            waiting.request.command_id,
            command_id="other",
            expected_version=waiting.version,
            kind="reply",
            wait_key=waiting.wait.key,
            decision=DecisionReply(
                choice="approve", basis_digest=waiting.wait.decision.basis_digest
            ),
        )
    payload = {
        "command_id": "approve",
        "expected_version": waiting.version,
        "kind": "reply",
        "wait_key": waiting.wait.key,
        "decision": {"choice": "approve", "basis_digest": waiting.wait.decision.basis_digest},
    }
    status, data = http(
        ProductWorkHttpApp(reopen(), authenticate=lambda h: P),
        "POST",
        f"/work/{waiting.request.command_id}/control",
        payload,
    )
    assert status == 200 and data["kind"] == "work"
    accepted = WorkFrame.model_validate_json(json.dumps(data["work"]))
    replay = answer(reopen(), waiting)
    assert replay == accepted and len(replay.decision_receipts) == 1
    for _ in range(3):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "completed" and source["delivered"] == ["report-v1"]
    assert answer(reopen(), waiting).status == "completed"
    assert len(current.decision_receipts) == 1
    with work_database() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM tool_execution.actions "
                "WHERE status='confirmed' AND command_id=%s",
                (waiting.pending.command_id,),
            ).fetchone()[0]
            == 1
        )


def test_changed_result_requires_revision_and_fresh_decision(work_database):
    svc, reopen, waiting, source = native(work_database, "revised-delivery")
    source["text"] = "report-v2"
    with pytest.raises(WorkConflict, match="changed"):
        chat_answer(svc, waiting)
    revised = chat_answer(reopen(), waiting, command="revise", choice="revise")
    assert revised.pending is None and not source["delivered"]
    for _ in range(2):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "waiting", current.messages
    assert current.wait.decision.basis_digest != waiting.wait.decision.basis_digest
    with pytest.raises(WorkConflict):
        chat_answer(
            reopen(), current, command="old-proof", digest=waiting.wait.decision.basis_digest
        )
    chat_answer(reopen(), current, command="approve-v2")
    for _ in range(3):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "completed" and source["delivered"] == ["report-v2"]
    assert [r.choice for r in current.decision_receipts] == ["revise", "approve"]


def test_expired_or_cancelled_decision_never_dispatches(work_database):
    svc, reopen, waiting, source = native(work_database, "expired-decision")
    svc.runner.clock = FrozenClock(NOW + timedelta(minutes=31))
    with pytest.raises(WorkConflict):
        answer(svc, waiting)
    current = svc.tick(P, waiting.request.command_id)
    assert current.status == "needs_attention" and not source["delivered"]
    svc.control(
        P,
        waiting.request.command_id,
        command_id="cancel",
        expected_version=current.version,
        kind="cancel",
    )
    assert (
        reopen().tick(P, waiting.request.command_id).status == "cancelled"
        and not source["delivered"]
    )


def test_accepted_result_changed_before_dispatch_corrects_without_effect(work_database):
    svc, reopen, waiting, source = native(work_database, "post-approval-change")
    chat_answer(svc, waiting)
    source["text"] = "report-v2"
    current = reopen().tick(P, waiting.request.command_id)
    assert not source["delivered"] and current.pending is None
    assert current.model_calls == waiting.model_calls
    for _ in range(2):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "waiting", current.messages
    chat_answer(reopen(), current, command="accept-current")
    for _ in range(3):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "completed" and source["delivered"] == ["report-v2"]


def test_live_observation_recheck_does_not_exceed_saved_tool_allowance(work_database):
    svc, reopen, waiting, source = native(
        work_database, "live-check-at-tool-limit", live_read=True, max_tool_calls=2
    )
    assert waiting.tool_calls == 2 and source["reads"] == 1
    answer(svc, waiting)
    current = reopen().tick(P, waiting.request.command_id)
    assert current.tool_calls == 2 and source["reads"] == 1 and not source["delivered"]
    assert current.results[-1].feedback.code == "live_basis_allowance"
    assert current.pending is None


def test_live_basis_drift_does_not_block_readback_of_an_already_sent_effect(work_database):
    svc, reopen, waiting, source = native(
        work_database,
        "live-basis-lost-write-response",
        live_read=True,
        publication_receipts={},
        lose_response=True,
    )
    answer(svc, waiting)
    sent = reopen().tick(P, waiting.request.command_id)
    assert sent.status == "needs_attention" and sent.results[-1].status == "uncertain"
    assert source["reads"] == 2 and source["delivered"] == ["report-v1"]
    source["text"] = "report-v2"
    recovered = reopen().control(
        P,
        sent.request.command_id,
        command_id="reconcile-approved-delivery",
        expected_version=sent.version,
        kind="reconcile",
    )
    assert recovered.pending is None and recovered.results[-1].status == "completed"
    assert json.loads(recovered.results[-1].data_json) == {"text": "report-v1"}
    assert source["reads"] == 2 and source["delivered"] == ["report-v1"]


def test_revision_issues_fresh_decision_even_when_same_action_is_proposed(work_database):
    svc, reopen, waiting, source = native(work_database, "same-basis-revision")
    chat_answer(svc, waiting, choice="revise", command="revise-original")
    current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "waiting" and not source["delivered"]
    assert current.wait.key != waiting.wait.key
    with pytest.raises(WorkConflict):
        chat_answer(svc, current, digest=waiting.wait.decision.basis_digest)
    chat_answer(svc, current, command="accept-new-episode")
    for _ in range(3):
        current = reopen().tick(P, waiting.request.command_id)
    assert current.status == "completed" and source["delivered"] == ["report-v1"]
