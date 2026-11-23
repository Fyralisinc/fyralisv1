"""Current source classification fences disclosures and later effects without losing history."""

from dataclasses import replace

import pytest

from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkDecision,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import (
    PostgresActionExecutor,
    ToolDispatcher,
    ToolInvocation,
    ToolRef,
    ToolResource,
)
from tests.execution.test_runner import Script, frame
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, REF, P, request, setup

WRITE = ToolRef(tool_id="current.delivery", version=1)


@pytest.mark.parametrize("during_thinking", [False, True])
def test_stronger_current_source_labels_are_retained_before_public_or_private_delivery(
    work_database, during_thinking
):
    _, state, source = setup()
    public = AccessLabel(tenant_id=P.tenant_id)
    private = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    scope = {"label": public, "writes": []}
    source = replace(
        source,
        resolve=lambda c, a: (
            ToolResource(
                connection_id="jira", resource_id="F-1", role="input", label=scope["label"]
            ),
        ),
    )

    def send(c, a):
        scope["writes"].append(a.resource_id)
        return source.invoke(c, a)

    writer = replace(
        source,
        ref=WRITE,
        effect="write",
        invoke=send,
        resolve=lambda c, a: (
            ToolResource(
                connection_id="jira",
                resource_id=a.resource_id,
                role="target",
                label=private if a.resource_id == "private" else public,
            ),
        ),
    )
    d = ToolDispatcher(
        connections=lambda k: state["connection"],
        grants=lambda p, r: state["grant"].model_copy(
            update={"tool": r, "effect": "write" if r == WRITE else "read"}
        ),
        effects=PostgresActionExecutor(work_database),
        clock=FrozenClock(NOW),
    )
    d.register(source)
    d.register(writer)
    decisions = [
        WorkDecision(
            kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
        ),
        WorkDecision(
            kind="invoke",
            invocation=ToolInvocation(
                command_id="public-send",
                tool=WRITE,
                arguments_json='{"resource_id":"public","count":2}',
            ),
        ),
        WorkDecision(
            kind="invoke",
            invocation=ToolInvocation(
                command_id="private-send",
                tool=WRITE,
                arguments_json='{"resource_id":"private","count":2}',
            ),
        ),
        WorkDecision(kind="complete", evidence_commands=("private-send",)),
    ]

    class Model(Script):
        def next(self, context):
            if during_thinking and context.frame.model_calls == 2:
                scope["label"] = private
            return super().next(context)

    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(d, Model(decisions), clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    req = frame(
        command_id="current-label-" + str(during_thinking),
        tools=(REF, WRITE),
        checks=(
            CompletionCheck(
                key="finding",
                description="Verify actual permitted delivery",
                tool=WRITE,
                pointer="/text",
                equals_json='"private:2"',
            ),
        ),
    ).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    if not during_thinking:
        scope["label"] = private
        assert private in svc.read(P, req.command_id).labels
        with pytest.raises(PermissionError):
            svc.read(P.model_copy(update={"compartments": frozenset()}), req.command_id)
    for _ in range(3):
        current = svc.tick(P, req.command_id)
    assert current.status == "completed" and scope["writes"] == ["private"]
    assert private in svc.store.read(P, req.command_id).labels
    # The old receipt itself remains immutable; the current Work restriction is monotone.
    assert current.results[0].access == public
    scope["label"] = public
    assert private in svc.read(P, req.command_id).labels
