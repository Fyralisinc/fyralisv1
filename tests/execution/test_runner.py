from datetime import timedelta

from fyralis.execution import (
    CompletionCheck,
    WorkDecision,
    WorkFrame,
    WorkRequest,
    WorkRunner,
    WorkWait,
)
from fyralis.foundation import FrozenClock
from tests.tools.test_dispatch import NOW, REF, P, request, setup


def frame(**changes):
    args = dict(
        command_id="review",
        # Retained pre-planning mechanics fixtures; planning has its own full native gates.
        planning_required=False,
        outcome="Read the exact finding and acquire reviewer context",
        checks=(
            CompletionCheck(
                key="finding",
                description="Read the finding",
                tool=REF,
                pointer="/text",
                equals_json='"F-1:2"',
            ),
        ),
        tools=(REF,),
        max_model_calls=8,
        max_tool_calls=4,
        deadline=NOW + timedelta(hours=1),
    )
    args.update(changes)
    return WorkFrame(request=WorkRequest(**args))


class Script:
    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.contexts = []

    def next(self, context):
        self.contexts.append(context)
        return next(self.decisions)


def advance(runner, value):
    value = runner.reserve_model(P, value)
    value = runner.decide(P, value)
    if value.pending is not None:
        value = runner.dispatch(P, value)
    return value


def test_correction_wait_and_completion_through_real_dispatcher():
    dispatcher, state, _ = setup()
    model = Script(
        [
            WorkDecision(kind="invoke", invocation=request('{"resource_id":"F-1"}', command="bad")),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="corrected"),
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="reviewer",
                    reason="human_decision",
                    question="Which authorized reviewer should receive the packet?",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ]
    )
    runner = WorkRunner(dispatcher, model, clock=FrozenClock(NOW))
    value = advance(runner, frame())
    assert value.results[0].feedback.code == "invalid_arguments"
    value = advance(runner, value)
    assert value.results[1].status == "completed"
    assert model.contexts[1].frame.results[0].feedback.fields == ("count",)
    value = advance(runner, value)
    assert value.status == "waiting"
    value = value.model_copy(
        update={"status": "queued", "wait": None, "messages": ("Reviewer supplied by requester",)}
    )
    value = advance(runner, value)
    assert value.status == "completed"
    assert state["calls"] == [value.results[1].command_id]


def test_completion_cannot_invent_evidence_or_redefine_the_outcome():
    dispatcher, _, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script([WorkDecision(kind="complete", evidence_commands=("invented",))]),
        clock=FrozenClock(NOW),
    )
    value = advance(runner, frame())
    assert value.status == "running"
    assert value.completion_commands == ()
    assert "does not meet" in value.messages[-1]


def test_zero_allowance_means_no_model_contact_and_tool_limit_prevents_dispatch():
    dispatcher, state, _ = setup()
    model = Script([WorkDecision(kind="invoke", invocation=request())])
    runner = WorkRunner(dispatcher, model, clock=FrozenClock(NOW))
    value = runner.reserve_model(P, frame(max_model_calls=0))
    assert value.status == "needs_attention" and not model.contexts
    value = advance(runner, frame(max_tool_calls=0))
    assert value.status == "needs_attention" and not state["calls"]


def test_cancel_guard_reaches_dispatch_boundary():
    from fyralis.tools import ToolRejected

    dispatcher, state, _ = setup()
    runner = WorkRunner(
        dispatcher,
        Script([WorkDecision(kind="invoke", invocation=request())]),
        clock=FrozenClock(NOW),
    )
    value = runner.decide(P, runner.reserve_model(P, frame()))

    def cancelled():
        raise ToolRejected("work_stopped", "Work was cancelled")

    value = runner.dispatch(P, value, cancelled)
    assert value.results[0].feedback.code == "work_stopped" and not state["calls"]
