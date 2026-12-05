from datetime import timedelta

import pytest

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


def test_exact_readback_rejects_wrong_identity_account_and_superseded_attempt():
    from datetime import timedelta

    from fyralis.execution.decisions import DecisionPrompt, DecisionReceipt
    from fyralis.execution.preparation_contracts import ExactWriteReadback, ReadbackField
    from fyralis.execution.runner import completion_satisfied
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolInvocation, ToolRef, ToolResource, ToolResult, canonical_json

    writer = ToolRef(tool_id="writer", version=1)
    reader = ToolRef(tool_id="reader", version=1)
    label = AccessLabel(tenant_id=P.tenant_id)
    expected = CompletionCheck(
        key="written",
        description="Read the exact saved effect.",
        tool=reader,
        resource_ids=frozenset({"same-id"}),
        pointer="/complete",
        equals_json="true",
        exact_write=ExactWriteReadback(
            write_tool=writer,
            fields=(
                ReadbackField(source="arguments", source_pointer="/rows", readback_pointer="/rows"),
                ReadbackField(
                    source="result", source_pointer="/effect_id", readback_pointer="/effect_id"
                ),
            ),
        ),
    )
    basis = frame(checks=(expected,), tools=(writer, reader))
    original = ToolInvocation(command_id="write", tool=writer, arguments_json='{"rows":[1,2]}')
    verify = ToolInvocation(command_id="verify", tool=reader, arguments_json="{}")
    target = ToolResource(
        connection_id="retained", resource_id="same-id", role="target", label=label
    )
    saved = ToolResult(
        command_id=original.command_id,
        tool=writer,
        status="completed",
        observed_at=NOW,
        access=label,
        data_json='{"effect_id":"new"}',
        resources=(target,),
    )
    seen = ToolResult(
        command_id=verify.command_id,
        tool=reader,
        status="completed",
        observed_at=NOW,
        access=label,
        data_json='{"complete":true,"rows":[1,2],"effect_id":"new"}',
        resources=(target.model_copy(update={"role": "input"}),),
    )
    verified = basis.model_copy(
        update={"invocations": (original, verify), "results": (saved, seen)}
    )
    assert completion_satisfied(verified, (verify.command_id,))
    discarded = original.model_copy(update={"command_id": "discarded-before-approval"})
    revision = DecisionReceipt(
        prompt=DecisionPrompt(
            requirement_id="approval",
            basis_digest="a" * 64,
            result_commands=("evidence",),
            step_key="deliver",
            action=discarded,
            expires_at=NOW + timedelta(minutes=1),
        ),
        choice="revise",
        actor_id=P.principal_id,
        command_id="revise",
        decided_at=NOW,
    )
    resumed = verified.model_copy(
        update={
            "invocations": (original, discarded, verify),
            "decision_receipts": (revision,),
        }
    )
    assert completion_satisfied(resumed, (verify.command_id,))
    assert not completion_satisfied(
        resumed.model_copy(
            update={
                "decision_receipts": (revision, revision.model_copy(update={"choice": "approve"})),
            }
        ),
        (verify.command_id,),
    )
    assert not completion_satisfied(
        resumed.model_copy(
            update={
                "pending": discarded,
            }
        ),
        (verify.command_id,),
    )
    latest = verify.model_copy(update={"command_id": "verify-again"})
    different = seen.model_copy(
        update={
            "command_id": latest.command_id,
            "data_json": '{"complete":true,"rows":[1,3],"effect_id":"new"}',
        }
    )
    changed = verified.model_copy(
        update={
            "invocations": (*verified.invocations, latest),
            "results": (*verified.results, different),
        }
    )
    assert not completion_satisfied(changed, (verify.command_id,))
    assert not completion_satisfied(changed, (verify.command_id, latest.command_id))
    assert completion_satisfied(
        changed.model_copy(
            update={
                "invocations": (
                    *verified.invocations,
                    latest.model_copy(update={"arguments_json": '{"id":"other"}'}),
                ),
            }
        ),
        (verify.command_id,),
    )
    sibling = original.model_copy(update={"command_id": "another-target"})
    sibling_result = saved.model_copy(
        update={
            "command_id": sibling.command_id,
            "resources": (target.model_copy(update={"resource_id": "other-id"}),),
        }
    )
    assert completion_satisfied(
        verified.model_copy(
            update={
                "invocations": (*verified.invocations, sibling),
                "results": (*verified.results, sibling_result),
            }
        ),
        (verify.command_id,),
    )
    variations = (
        {"results": (seen,)},
        {"invalidated_commands": (original.command_id,)},
        {"invalidated_commands": (verify.command_id,)},
        {"invocations": (verify, original)},
        {
            "invocations": (
                *verified.invocations,
                original.model_copy(update={"command_id": "new-attempt"}),
            )
        },
        {
            "results": (
                saved,
                seen.model_copy(
                    update={
                        "data_json": canonical_json(
                            {"complete": True, "effect_id": "older", "rows": [1, 2]}
                        ),
                    }
                ),
            )
        },
        {
            "results": (
                saved,
                seen.model_copy(
                    update={
                        "resources": (
                            seen.resources[0].model_copy(update={"connection_id": "other-account"}),
                        ),
                    }
                ),
            )
        },
    )
    for variation in variations:
        assert not completion_satisfied(verified.model_copy(update=variation), (verify.command_id,))


def test_exact_readback_scope_is_checked_before_opening_approval():
    from dataclasses import replace

    from fyralis.execution import WorkWait
    from fyralis.execution.preparation_contracts import ExactWriteReadback, ReadbackField
    from fyralis.tools import ToolDispatcher, ToolRef
    from tests.tools.test_dispatch import EphemeralEffects

    _, world, writer = setup("write")
    reader = ToolRef(tool_id="test.issue.verify", version=1)
    grants = {REF: world["grant"]}
    broker = ToolDispatcher(
        connections=lambda _: world["connection"],
        grants=lambda _, tool: grants.get(tool),
        effects=EphemeralEffects(),
        clock=FrozenClock(NOW),
    )
    broker.register(writer)
    broker.register(replace(writer, ref=reader, effect="read"))
    check = CompletionCheck(
        key="verified",
        description="Match the exact approved write.",
        tool=reader,
        resource_ids=frozenset({"F-1"}),
        pointer="/text",
        equals_json='"F-1:1"',
        exact_write=ExactWriteReadback(
            write_tool=REF,
            fields=(
                ReadbackField(
                    source="arguments", source_pointer="/count", readback_pointer="/count"
                ),
                ReadbackField(source="result", source_pointer="/text", readback_pointer="/text"),
            ),
        ),
    )
    basis = frame(checks=(check,), tools=(REF, reader)).model_copy(
        update={"status": "running", "phase": "tool_reserved", "pending": request()}
    )
    opened = []
    runner = WorkRunner(broker, Script([]), clock=FrozenClock(NOW))

    def decision(_principal, work):
        opened.append(work.pending)
        return WorkWait(
            key="approve",
            reason="human_decision",
            question="Approve this exact draft?",
            expires_at=work.request.deadline,
        )

    runner.action_decision = decision
    denied = runner.dispatch(P, basis)
    assert denied.status == "needs_attention" and not opened and not world["calls"]
    grants[reader] = grants[REF].model_copy(update={"tool": reader, "effect": "read"})
    wrong = basis.model_copy(update={"pending": request('{"resource_id":"public","count":1}')})
    denied = runner.dispatch(P, wrong)
    assert denied.status == "needs_attention" and not opened and not world["calls"]
    accepted = runner.dispatch(P, basis)
    assert accepted.status == "waiting" and opened == [basis.pending] and not world["calls"]


def test_goal_result_uses_exact_producer_account_and_latest_issued_attempt():
    from types import SimpleNamespace

    from fyralis.app.goal_verification_recovery import settle_saved_read
    from fyralis.execution import WorkConflict, WorkPlan, WorkPlanStep
    from fyralis.execution.goal_pursuit import GoalResultRequirement, GoalStepBasis
    from fyralis.execution.preparation_contracts import PursuitBoundStep
    from fyralis.execution.runner import completion_satisfied
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolInvocation, ToolResource, ToolResult

    label = AccessLabel(tenant_id=P.tenant_id)
    resource = ToolResource(
        connection_id="calendar-account", resource_id="november-27", role="input", label=label
    )
    requirement = GoalResultRequirement(
        tool=REF,
        pointer="/hours",
        producer_step="current-calendar",
        connection_id=resource.connection_id,
        resource_ids=(resource.resource_id,),
        query={"/day": "2026-11-27"},
    )
    step = GoalStepBasis(
        pursuit_id="pursuit",
        goal_id="g",
        goal_version="v",
        assessment_id="a",
        next_run_id="n",
        proposal_digest="next",
        required_results=(requirement,),
    )
    basis = frame(
        goal_step=step,
        goal_id=step.goal_id,
        goal_version=step.goal_version,
        goal_next_run_id=step.next_run_id,
        step_bindings=tuple(
            PursuitBoundStep(
                key=key,
                local_step_key=key,
                proposal_receipt_id="proposal",
                draft_digest="a" * 64,
                tools=(REF,),
            )
            for key in ("current-calendar", "historical-calendar")
        ),
    ).request

    def read(command, payload, *, account=resource.connection_id):
        return ToolResult(
            command_id=command,
            tool=REF,
            status="completed",
            observed_at=NOW,
            data_json=payload,
            access=label,
            resources=(resource.model_copy(update={"connection_id": account}),),
        )

    current = read("new", '{"text":"F-1:2","hours":null}')
    older = read("old", '{"text":"F-1:2","hours":8}')
    other = read("last-week", '{"text":"F-1:2","hours":14}')
    value = WorkFrame(
        request=basis,
        invocations=tuple(
            ToolInvocation(command_id=command, tool=REF, arguments_json='{"day":"2026-11-27"}')
            for command in ("old", "last-week", "new")
        ),
        results=(current, other, older),  # Response order differs from issuance order.
        invocation_steps={
            "old": "current-calendar",
            "new": "current-calendar",
            "last-week": "historical-calendar",
        },
    )
    assert not completion_satisfied(value, ("new",))
    assert not completion_satisfied(value, ("last-week",))
    nullable = GoalResultRequirement.model_validate(
        {**requirement.model_dump(), "null_is_value": True}
    )
    nullable_basis = basis.model_copy(
        update={
            "goal_step": step.model_copy(
                update={
                    "required_results": (nullable,),
                }
            )
        }
    )
    assert completion_satisfied(value.model_copy(update={"request": nullable_basis}), ("new",))
    absent = read("new", '{"text":"F-1:2"}')
    assert not completion_satisfied(
        value.model_copy(
            update={
                "request": nullable_basis,
                "results": (absent, other, older),
            }
        ),
        ("new",),
    )
    wrong = read("new", '{"text":"F-1:2","hours":8}', account="different-calendar")
    assert not completion_satisfied(
        value.model_copy(update={"results": (wrong, other, older)}), ("new",)
    )
    matching = read("new", '{"text":"F-1:2","hours":0}')
    assert completion_satisfied(
        value.model_copy(update={"results": (matching, other, older)}), ("new",)
    )
    wrong_query = value.invocations[-1].model_copy(
        update={"arguments_json": '{"day":"2026-11-20"}'}
    )
    assert not completion_satisfied(
        value.model_copy(
            update={
                "results": (matching, other, older),
                "invocations": (*value.invocations[:-1], wrong_query),
            }
        ),
        ("new",),
    )

    description = SimpleNamespace(
        tool=REF,
        effect="read",
        connection_id=resource.connection_id,
        output_schema_json='{"properties":{"hours":{"x-fyralis-null-is-value":true}}}',
    )
    dispatcher = SimpleNamespace(
        discover=lambda *args, **kwargs: (description,),
        result_is_current=lambda *args, **kwargs: True,
    )
    service = SimpleNamespace(host=SimpleNamespace(dispatcher=dispatcher))
    stopped = value.model_copy(
        update={
            "status": "needs_attention",
            "phase": "model_reserved",
            "plan_history": (
                WorkPlan(
                    version=1,
                    reason="Read calendar",
                    steps=(WorkPlanStep(key="current-calendar", action="Read current calendar"),),
                    completion_keys=tuple(check.key for check in basis.checks),
                ),
            ),
        }
    )
    recovered = settle_saved_read(service, P, stopped)
    assert recovered.status == "completed" and recovered.completion_commands == ("new",)
    assert recovered.request == stopped.request and recovered.results == stopped.results
    assert completion_satisfied(
        WorkFrame.model_validate_json(recovered.model_dump_json()), ("new",)
    )
    dispatcher.result_is_current = lambda *args, **kwargs: False
    with pytest.raises(WorkConflict, match="no longer current"):
        settle_saved_read(service, P, stopped)
