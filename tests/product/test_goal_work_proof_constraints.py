"""Exact proof eligibility composes timing, source state and present authority."""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

from fyralis.app.goal_work_proof import work_criterion_witness
from fyralis.execution.contracts import CompletionCheck
from fyralis.execution.preparation_contracts import ExactWriteReadback, ReadbackField
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.semantic_loop.goals import GoalSuccessCriterion, GoalWorkProof, GoalWorkReadProof
from fyralis.tools import ToolDispatcher, ToolInvocation, ToolRef, ToolResource, ToolResult
from tests.tools.test_dispatch import NOW, P, request, setup


def test_current_timed_native_read_requires_authority_and_source_revision():
    _, authority, binding = setup()
    source = {"revision": 1}

    def read(context, arguments):
        original = binding.invoke(context, arguments)
        return original.model_copy(update={"text": str(source["revision"])})

    def registered(*, authoritative):
        dispatcher = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=lambda *_: authority["grant"],
            clock=FrozenClock(NOW),
        )
        dispatcher.register(
            replace(
                binding,
                invoke=read,
                output_is_current=lambda _, __, result: result.text == str(source["revision"]),
                authoritative_output_currentness=authoritative,
            )
        )
        return dispatcher

    dispatcher = registered(authoritative=True)
    criterion = GoalSuccessCriterion(
        key="current-state",
        statement="Observe the approved value by the deadline and confirm it still applies.",
        occurred_by=NOW,
        requires_current_state=True,
        work_proof=GoalWorkReadProof(
            read_tool_id=binding.ref.tool_id,
            read_tool_version=binding.ref.version,
            connection_id="jira",
            resource_id="F-1",
            fields={"/text": "1"},
        ),
    )
    original = SimpleNamespace(evidence_id="saved-original")
    service = SimpleNamespace(host=SimpleNamespace(dispatcher=dispatcher))

    def verify(invocation):
        result = dispatcher.invoke(P, invocation)
        assert result.status == "completed"
        return {original.evidence_id: (SimpleNamespace(invocations=(invocation,)), result)}

    def witness(current_criterion, results):
        return work_criterion_witness(service, P, None, current_criterion, (original,), results)

    saved = verify(request())
    assert witness(criterion, saved) == original
    service.host.dispatcher = registered(authoritative=False)
    assert witness(criterion, saved) is None
    service.host.dispatcher = dispatcher
    earlier_deadline = criterion.model_copy(update={"occurred_by": NOW - timedelta(seconds=1)})
    assert witness(earlier_deadline, saved) is None
    source["revision"] = 2
    assert witness(criterion, saved) is None
    source["revision"] = 1
    grant = authority["grant"]
    authority["grant"] = grant.model_copy(update={"revoked": True})
    assert witness(criterion, saved) is None
    authority["grant"] = grant
    assert witness(criterion, saved) == original
    assert authority["calls"] == ["cmd1"]


def test_timed_approved_effect_uses_confirmed_write_time_when_readback_arrives_later():
    label = AccessLabel(tenant_id=P.tenant_id)
    write_tool = ToolRef(tool_id="records.write", version=1)
    read_tool = ToolRef(tool_id="records.read", version=1)
    writer = ToolInvocation(
        command_id="write-1", tool=write_tool, arguments_json='{"text":"approved"}'
    )
    reader = ToolInvocation(command_id="read-1", tool=read_tool, arguments_json='{"id":"123"}')
    resource = ToolResource(
        connection_id="records", resource_id="task-1", role="target", label=label
    )
    written = ToolResult(
        command_id=writer.command_id,
        tool=write_tool,
        status="completed",
        observed_at=NOW,
        data_json='{"id":"123"}',
        resources=(resource,),
        access=label,
    )
    observed = ToolResult(
        command_id=reader.command_id,
        tool=read_tool,
        status="completed",
        observed_at=NOW + timedelta(minutes=10),
        data_json='{"id":"123","text":"approved","verified":true}',
        resources=(resource.model_copy(update={"role": "input"}),),
        access=label,
    )
    check = CompletionCheck(
        key="exact",
        description="Independently verify the exact approved write.",
        tool=read_tool,
        pointer="/verified",
        equals_json="true",
        resource_ids=frozenset({"task-1"}),
        exact_write=ExactWriteReadback(
            write_tool=write_tool,
            fields=(
                ReadbackField(source="result", source_pointer="/id", readback_pointer="/id"),
                ReadbackField(source="arguments", source_pointer="/text", readback_pointer="/text"),
            ),
        ),
    )
    criterion = GoalSuccessCriterion(
        key="notice",
        statement="Publish the exact notice by 5 p.m.",
        occurred_by=NOW,
        work_proof=GoalWorkProof(
            write_tool_id=write_tool.tool_id,
            write_tool_version=1,
            connection_id="records",
            resource_id="task-1",
            arguments={"text": "approved"},
        ),
    )
    state = SimpleNamespace(pursuit_id="pursuit", verification=None)
    step = SimpleNamespace(pursuit_id=state.pursuit_id)
    original = SimpleNamespace(evidence_id="readback")
    receipts = {"write-1"}

    def witness(write_result):
        frame = SimpleNamespace(
            request=SimpleNamespace(goal_step=step, checks=(check,)),
            results=(write_result, observed),
            invocations=(writer, reader),
            invalidated_commands=(),
            verified_checks={check.key: reader.command_id},
        )
        service = SimpleNamespace(
            _approval_receipt=lambda _, __, item: object() if item.command_id in receipts else None
        )
        return work_criterion_witness(
            service,
            P,
            state,
            criterion,
            (original,),
            {original.evidence_id: (frame, observed)},
        )

    assert witness(written) == original
    assert witness(written.model_copy(update={"observed_at": NOW + timedelta(seconds=1)})) is None
    receipts.clear()
    assert witness(written) is None
