import json
from datetime import timedelta

import pytest
from pydantic import Field

from fyralis.execution import (
    ArgumentConstraint,
    ArgumentHandoff,
    BoundStep,
    CompletionCheck,
    InvocationInputReference,
    PostgresWorkStore,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
)
from tests.execution.test_runner import Script
from tests.tools.test_dispatch import NOW, P


class Input(Contract):
    resource_id: str
    count: int = Field(ge=1, le=1000)


class Output(Contract):
    count: int


@pytest.mark.parametrize("refresh_source", [False, True])
def test_native_plan_handoff_rejection_explicit_correction_materialization_and_completion(
    connection_factory,
    refresh_source,
):
    source, target = (
        ToolRef(tool_id="source.read", version=1),
        ToolRef(tool_id="target.read", version=1),
    )
    connection = ToolConnection(
        connection_id="local",
        tenant_id=P.tenant_id,
        provider="local",
        actor_id="operator",
        generation=1,
    )
    calls = []
    current = [True]
    d = ToolDispatcher(
        connections=lambda key: connection,
        grants=lambda p, t: ToolGrant(
            grant_id=t.tool_id,
            issuer_id="host",
            tenant_id=p.tenant_id,
            principal_id=p.principal_id,
            tool=t,
            connection_id="local",
            connection_generation=1,
            effect="read",
            resource_ids=frozenset({"F-1"}),
            valid_until=NOW + timedelta(days=1),
        ),
        clock=FrozenClock(NOW),
    )
    for ref in (source, target):

        def invoke(ctx, args):
            current[0] = True
            calls.append((ctx.command_id, args.count))
            return Output(count=args.count)

        d.register(
            ToolBinding(
                ref,
                ref.tool_id,
                "read",
                "local",
                Input,
                Output,
                lambda c, a: (
                    ToolResource(
                        connection_id="local",
                        resource_id=a.resource_id,
                        role="input",
                        label=AccessLabel(tenant_id=P.tenant_id),
                    ),
                ),
                invoke,
                output_is_current=lambda c, a, o: current[0],
            )
        )
    source_step = BoundStep(
        capability_id="native",
        capability_version=1,
        local_step_key="read",
        key="read",
        tools=(source,),
    )
    target_step = BoundStep(
        capability_id="native",
        capability_version=1,
        local_step_key="use",
        key="use",
        tools=(target,),
    )
    req = WorkRequest(
        command_id="typed-handoff",
        outcome="Use the confirmed count",
        checks=(
            CompletionCheck(
                key="count",
                description="Exact confirmed value",
                tool=target,
                pointer="/count",
                equals_json="2",
            ),
        ),
        tools=(source, target),
        resource_ids=frozenset({"F-1"}),
        max_model_calls=10,
        max_tool_calls=3,
        deadline=NOW + timedelta(hours=1),
        step_bindings=(source_step, target_step),
        handoffs=(
            ArgumentHandoff(
                source_step="read",
                target_step="use",
                source_tool=source,
                target_tool=target,
                output_pointer="/count",
                argument_pointer="/count",
            ),
        ),
        argument_constraints=(
            ArgumentConstraint(
                step_key="use", tool=target, pointer="/resource_id", equals_json='"F-1"'
            ),
        ),
    )

    def call(command, tool, count):
        return ToolInvocation(
            command_id=command,
            tool=tool,
            arguments_json=json.dumps({"resource_id": "F-1", "count": count}),
        )

    model = Script(
        [
            WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Small native plan",
                    steps=(
                        WorkPlanStep(key="read", action="Read source"),
                        WorkPlanStep(key="use", action="Use count", depends_on=("read",)),
                    ),
                    completion_keys=("count",),
                ),
            ),
            WorkDecision(kind="invoke", step_key="read", invocation=call("wrong-tool", target, 2)),
            WorkDecision(kind="invoke", step_key="read", invocation=call("source", source, 2)),
            WorkDecision(
                kind="invoke", step_key="use", invocation=call("missing-source", target, 999)
            ),
            WorkDecision(
                kind="invoke",
                step_key="use",
                invocation=call("corrected", target, 999),
                input_references=(
                    InvocationInputReference(
                        target_pointer="/count",
                        source_command_id="refreshed" if refresh_source else "source",
                        output_pointer="/count",
                    ),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ]
    )
    if refresh_source:
        decisions = list(model.decisions)
        revised = decisions[0].plan.model_copy(
            update={"version": 2, "reason": "Refresh moved source"}
        )
        decisions[3:3] = [
            WorkDecision(kind="plan", plan=revised),
            WorkDecision(kind="invoke", step_key="read", invocation=call("refreshed", source, 2)),
        ]
        model = Script(decisions)
    svc = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(d, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    svc.submit(P, req)
    for index in range(8 if refresh_source else 6):
        if refresh_source and index == 3:
            current[0] = False
        result = svc.tick(P, req.command_id)
    assert result.status == "completed"
    assert result.model_calls == (8 if refresh_source else 6)
    assert result.tool_calls == (3 if refresh_source else 2)
    assert [count for _, count in calls] == ([2, 2, 2] if refresh_source else [2, 2])
    assert bool(result.invalidated_commands) == refresh_source
    assert any("bound to this exact canonical step" in text for text in result.messages)
    assert any("exact confirmed sources" in text for text in result.messages)
    assert len(result.invocation_sources) == (3 if refresh_source else 2)
    assert json.loads(result.invocations[-1].arguments_json)["count"] == 2
    restarted = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(d, Script([]), clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    assert restarted.read(P, req.command_id) == result
