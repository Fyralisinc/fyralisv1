import json
import subprocess

import pytest

from fyralis.execution import WorkContext, WorkDecision
from fyralis.execution.context import build_work_context
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from tests.execution.test_runner import frame
from tests.support.work_decision_wire import work_wire


def test_work_transport_closes_schema_and_exposes_only_typed_decision(tmp_path):
    from tests.tools.test_dispatch import P, request, setup

    dispatcher, _, _ = setup()

    def runner(command, prompt, workspace, timeout):
        assert "WORK_CONTEXT_JSON" in prompt
        assert "reason=human_decision is only" in prompt
        assert "uses reason=external_event, including a human" in prompt
        assert "wait rather\nthan repeatedly polling unchanged history" in prompt
        assert "kind=complete with current confirmed evidence records a READY" in prompt
        assert "Each new wait episode receives a fresh host key" in prompt
        assert "continue its next action rather than planning again" in prompt
        assert "Historical messages are an audit trail" in prompt
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())

        def check(value):
            if isinstance(value, dict):
                assert "default" not in value
                assert "oneOf" not in value
                assert "discriminator" not in value
                if value.get("type") == "object":
                    assert set(value["required"]) == set(value["properties"])
                    assert value["additionalProperties"] is False
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)

        check(schema)
        for choice in schema["properties"]["decision"]["anyOf"]:
            properties = choice["properties"]
            if "invocation" in properties:
                assert "command_id" not in properties["invocation"]["properties"]
                assert "corrects_command_id" not in properties["invocation"]["properties"]
            if "wait" in properties:
                assert "key" not in properties["wait"]["properties"]
        assert "--ignore-user-config" in command and "shell_tool" in command
        response = WorkDecision(kind="invoke", invocation=request())
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(response)))
        return subprocess.CompletedProcess(command, 0, "", "")

    model = CodexWorkModel(CodexCliConfig(), runner=runner)
    result = model.next(build_work_context(frame=frame(), tools=dispatcher.discover(P)))
    assert result.invocation.tool == request().tool
    from fyralis.execution.runner import operation_id

    assert result.invocation.command_id == operation_id(frame().request.command_id, "model:0")
    assert result.invocation.arguments_json == json.dumps(
        json.loads(request().arguments_json), ensure_ascii=False, separators=(",", ":")
    )
    assert json.loads(result.invocation.arguments_json) == json.loads(request().arguments_json)


def test_native_local_tool_defaults_are_closed_after_composing_the_full_work_wire():
    from fyralis.connectors.operations.document_handoff import (
        DocumentHandoffInput,
        DocumentHandoffVerification,
    )
    from fyralis.connectors.operations.local_formats import DocumentRender
    from fyralis.connectors.operations.workbench import ArtifactHead, ArtifactView
    from fyralis.execution import CompletionCheck
    from fyralis.tools import ArtifactOutput, ArtifactPreview, ArtifactRef, ToolDescription, ToolRef

    contracts = (
        ("artifact.head", ArtifactHead, ArtifactRef),
        ("artifact.preview", ArtifactView, ArtifactPreview),
        ("document.render", DocumentRender, ArtifactOutput),
        ("document.verify_handoff", DocumentHandoffInput, DocumentHandoffVerification),
    )
    tools = tuple(
        ToolDescription(
            tool=ToolRef(tool_id=name, version=1),
            description=name,
            effect="write" if name == "document.render" else "read",
            connection_id="local",
            input_schema_json=json.dumps(incoming.model_json_schema()),
            output_schema_json=json.dumps(outgoing.model_json_schema()),
            resource_ids=("files",),
        )
        for name, incoming, outgoing in contracts
    )
    value = frame(
        tools=tuple(t.tool for t in tools),
        checks=(
            CompletionCheck(
                key="source",
                description="Read the original",
                tool=tools[0].tool,
                pointer="/artifact_id",
                equals_json='"original.md"',
            ),
        ),
        resource_ids=frozenset({"files"}),
    )
    contacts = []

    def transport(command, prompt, workspace, timeout):
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())

        def check(node):
            if isinstance(node, dict):
                assert "default" not in node
                if node.get("type") == "object":
                    assert node.get("required") == list(node.get("properties", {}))
                    assert node.get("additionalProperties") is False
                for item in node.values():
                    check(item)
            elif isinstance(node, list):
                for item in node:
                    check(item)

        check(schema)
        contacts.append(schema)
        (workspace / "company-work-response.json").write_text(
            json.dumps(
                {
                    "decision": {
                        "kind": "invoke",
                        "step_key": None,
                        "invocation": {
                            "tool": "artifact.head@1",
                            "arguments": {
                                "resource_id": "files",
                                "artifact_id": "original.md",
                                "revision": None,
                            },
                        },
                        "correction": None,
                        "handoff_sources": {},
                    }
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexWorkModel(CodexCliConfig(), runner=transport).next(
        build_work_context(frame=value, tools=tools)
    )
    assert len(contacts) == 1
    assert result.invocation.tool == tools[0].tool
    assert ArtifactHead.model_validate_json(result.invocation.arguments_json) == ArtifactHead(
        resource_id="files", artifact_id="original.md"
    )


def test_host_owned_fields_complete_on_first_attempt_through_native_transport_and_runner():
    from fyralis.execution import WorkContext, WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_planning import plan
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, request, setup

    dispatcher, state, _ = setup()
    calls = []

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        calls.append(context)
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        choices = schema["properties"]["decision"]["anyOf"]
        if len(calls) == 1:
            options = {item["properties"]["kind"]["const"]: item for item in choices}
            assert len(choices) == len(options) == 2
            assert set(options) == {"inspect", "plan"}
            properties = options["plan"]["properties"]["plan"]["properties"]
            assert "version" not in properties and "completion_keys" not in properties
            response = WorkDecision(kind="plan", plan=plan())
        elif len(calls) == 2:
            response = WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
            )
        else:
            complete = next(c for c in choices if c["properties"]["kind"]["const"] == "complete")
            assert "step_key" not in complete["properties"]
            response = WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            )
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(response)))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    value = frame(planning_required=True, max_model_calls=3)
    original = value.request
    for _ in range(3):
        value = advance(runner, value)
    assert value.status == "completed" and value.model_calls == 3
    assert len(state["calls"]) == 1 and value.request == original
    assert value.plan_history == (plan(),)


@pytest.mark.parametrize("note", [None, '  \u03b1\t"quoted"  '])
def test_optional_tool_arguments_remain_optional_and_byte_preserved(note):
    from dataclasses import replace

    from fyralis.execution import WorkRunner
    from fyralis.foundation import Contract, FrozenClock
    from fyralis.tools import ToolDispatcher
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, P, request, setup

    class OptionalInput(Contract):
        resource_id: str
        count: int
        note: str = "default note"

    _, state, binding = setup()
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: state["grant"],
        clock=FrozenClock(NOW),
    )
    dispatcher.register(replace(binding, input_type=OptionalInput))
    arguments = '{ "resource_id": "F-1", "count": 2 }'
    if note is not None:
        arguments = json.dumps({"resource_id": "F-1", "count": 2, "note": note})

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        tool_schema = json.loads(context.tools[0].input_schema_json)
        assert "note" not in tool_schema["required"]
        assert tool_schema["properties"]["note"]["default"] == "default note"
        decision = WorkDecision(kind="invoke", invocation=request(arguments))
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(decision)))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    value = advance(runner, frame(max_model_calls=1))
    assert value.results[0].status == "completed" and len(state["calls"]) == 1
    assert json.loads(value.invocations[0].arguments_json) == json.loads(arguments)
    if note is not None:
        assert json.loads(value.invocations[0].arguments_json)["note"] == note
    else:
        assert "note" not in json.loads(value.invocations[0].arguments_json)
    assert (
        json.loads(dispatcher.discover(P)[0].input_schema_json) == OptionalInput.model_json_schema()
    )


@pytest.mark.parametrize(
    "mistake",
    ["null_invocation", "wrong_version", "bad_arguments", "extra_fields", "authored_identity"],
)
def test_invalid_wire_corrects_without_dispatch_or_allowance_reset(mistake):
    from fyralis.execution import WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, request, setup

    dispatcher, state, _ = setup()
    calls = []

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        calls.append(context)
        if len(calls) <= 2:
            wire = work_wire(
                WorkDecision(
                    kind="invoke",
                    invocation=request('{"resource_id":"F-1","count":2}', command="valid"),
                )
            )
            if len(calls) == 1:
                decision = wire["decision"]
                if mistake == "null_invocation":
                    decision["invocation"] = None
                elif mistake == "wrong_version":
                    decision["invocation"]["tool"] = "test.issue.read@2"
                elif mistake == "bad_arguments":
                    decision["invocation"]["arguments"] = {"resource_id": "F-1", "count": 0}
                elif mistake == "authored_identity":
                    decision["invocation"]["command_id"] = "model-authored"
                else:
                    decision["wait"] = None
            else:
                if mistake == "bad_arguments":
                    assert context.frame.results[-1].feedback.code == "invalid_arguments"
                    assert not context.correctable_commands
                else:
                    assert "Invalid work decision" in context.frame.messages[-1]
                assert not state["calls"]
        else:
            wire = work_wire(
                WorkDecision(
                    kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
                )
            )
        (workspace / "company-work-response.json").write_text(json.dumps(wire))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    value = frame(max_model_calls=3)
    original = value.request
    for _ in range(3):
        value = advance(runner, value)
    assert value.status == "completed" and value.model_calls == 3
    if mistake == "bad_arguments":
        assert value.tool_calls == 2  # Invalid business arguments consume the original tool budget.
    else:
        assert value.tool_calls == 1
    assert len(state["calls"]) == 1
    assert value.request == original


def test_current_bound_tools_and_host_owned_handoffs_complete_first_attempt():
    from dataclasses import replace

    from fyralis.execution import (
        ArgumentConstraint,
        ArgumentHandoff,
        BoundStep,
        CompletionCheck,
        InvocationInputReference,
        WorkPlan,
        WorkPlanStep,
        WorkRunner,
    )
    from fyralis.foundation import Contract, FrozenClock
    from fyralis.providers.work import _work_schema
    from fyralis.tools import ToolDispatcher
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, REF, P, request, setup

    class Count(Contract):
        count: int

    dispatcher, state, binding = setup()

    # A local read adapter returns typed data; no company provider or effect executor.
    def invoke(ctx, arguments):
        state["calls"].append(ctx.command_id)
        return Count(count=arguments.count)

    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: state["grant"],
        clock=FrozenClock(NOW),
    )
    dispatcher.register(replace(binding, output_type=Count, invoke=invoke))
    steps = tuple(
        BoundStep(
            capability_id="native", capability_version=1, local_step_key=key, key=key, tools=(REF,)
        )
        for key in ("inspect", "verify")
    )
    value = frame(
        planning_required=True,
        max_model_calls=4,
        checks=(
            CompletionCheck(
                key="finding",
                description="Use confirmed count",
                tool=REF,
                pointer="/count",
                equals_json="2",
            ),
        ),
        step_bindings=steps,
        handoffs=(
            ArgumentHandoff(
                source_step="inspect",
                target_step="verify",
                source_tool=REF,
                target_tool=REF,
                output_pointer="/count",
                argument_pointer="/count",
            ),
        ),
        argument_constraints=(
            ArgumentConstraint(
                step_key="verify", tool=REF, pointer="/resource_id", equals_json='"F-1"'
            ),
        ),
    )
    original = value.request
    calls = []

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        calls.append(context)
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        choices = schema["properties"]["decision"]["anyOf"]
        if len(calls) == 1:
            response = WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Use the confirmed count",
                    completion_keys=("finding",),
                    steps=(
                        WorkPlanStep(key="inspect", action="Read count"),
                        WorkPlanStep(
                            key="verify", action="Use source count", depends_on=("inspect",)
                        ),
                    ),
                    unknowns=("Whether the source count is sufficient",),
                ),
            )
        elif len(calls) == 2:
            assert [
                c["properties"]["step_key"].get("const")
                for c in choices
                if c["properties"]["kind"]["const"] == "invoke"
            ] == ["inspect"]
            response = WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="source"),
            )
        elif len(calls) == 3:
            source = context.frame.results[-1].command_id
            target = next(
                c
                for c in choices
                if c["properties"]["kind"]["const"] == "invoke"
                and c["properties"]["step_key"].get("const") == "verify"
            )
            assert target["properties"]["handoff_sources"]["properties"]["/count"]["enum"] == [
                source
            ]
            assert "arguments" in target["properties"]["invocation"]["properties"]
            assert "arguments_json" not in target["properties"]["invocation"]["properties"]
            response = WorkDecision(
                kind="invoke",
                step_key="verify",
                invocation=request('{"resource_id":"F-1","count":1}', command="target"),
                input_references=(
                    InvocationInputReference(
                        target_pointer="/count", source_command_id=source, output_pointer="/count"
                    ),
                ),
            )
        else:
            response = WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            )
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(response)))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    for _ in range(4):
        value = advance(runner, value)
    assert value.status == "completed" and value.model_calls == 4 and value.tool_calls == 2
    assert json.loads(value.invocations[-1].arguments_json)["count"] == 2
    assert value.invocation_sources[value.invocations[-1].command_id][0].output_pointer == "/count"
    assert value.request == original
    assert value.plan_history[-1].unknowns == ("Whether the source count is sufficient",)
    # Invalidated predecessors cannot be offered as reusable input sources.
    invalid = value.model_copy(update={"invalidated_commands": (value.results[0].command_id,)})
    choices = _work_schema(build_work_context(frame=invalid, tools=dispatcher.discover(P)))[
        "properties"
    ]["decision"]["anyOf"]
    assert not any(
        c["properties"]["kind"]["const"] == "invoke"
        and c["properties"]["step_key"].get("const") == "verify"
        for c in choices
    )


def test_host_replan_uses_saved_next_version_and_original_completion_keys():
    from fyralis.execution import WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_planning import plan
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, setup

    dispatcher, state, _ = setup()
    authored = plan(version=2, keys=("model-must-not-redefine",))

    def transport(command, prompt, workspace, timeout):
        (workspace / "company-work-response.json").write_text(
            json.dumps(work_wire(WorkDecision(kind="plan", plan=authored)))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    original = frame(planning_required=True)
    value = original.model_copy(
        update={"plan_history": (plan(version=6),), "plan_needs_revision": True}
    )
    value = advance(runner, value)
    expected = authored.model_copy(update={"version": 7, "completion_keys": ("finding",)})
    assert value.plan_history[-1] == expected and value.request == original.request
    assert not state["calls"] and value.model_calls == 1


def test_unavailable_completion_and_tool_allowance_keep_unknown_wait_expressible():
    from datetime import timedelta

    from fyralis.execution import WorkRunner, WorkWait
    from fyralis.foundation import FrozenClock
    from fyralis.providers.work import _work_schema
    from tests.execution.test_runner import Script, advance
    from tests.tools.test_dispatch import NOW, P, request, setup

    dispatcher, state, _ = setup()
    # This completed read is real but fails the original exact completion predicate.
    read = WorkRunner(
        dispatcher,
        Script([WorkDecision(kind="invoke", invocation=request())]),
        clock=FrozenClock(NOW),
    )
    value = advance(read, frame(max_tool_calls=1))
    assert value.results[-1].status == "completed"
    issued = _work_schema(build_work_context(frame=value, tools=dispatcher.discover(P)))
    kinds = {
        choice["properties"]["kind"]["const"]
        for choice in issued["properties"]["decision"]["anyOf"]
    }
    assert "invoke" not in kinds and "complete" not in kinds and "wait" in kinds
    unknown = WorkWait(
        key="missing-finding",
        reason="external_event",
        question="The exact required finding remains unconfirmed.",
        expires_at=NOW + timedelta(minutes=5),
    )

    def transport(command, prompt, workspace, timeout):
        (workspace / "company-work-response.json").write_text(
            json.dumps(work_wire(WorkDecision(kind="wait", wait=unknown)))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    wait = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    saved = advance(wait, value)
    from fyralis.execution.runner import operation_id

    assert saved.status == "waiting" and saved.request == value.request
    assert saved.wait == unknown.model_copy(
        update={"key": operation_id(value.request.command_id, f"wait:{saved.model_calls}")}
    )
    assert len(state["calls"]) == 1 and saved.model_calls == 2


def test_exhausted_tool_budget_still_offers_completion_from_saved_read():
    from fyralis.execution import WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, request, setup

    dispatcher, state, _ = setup()
    menus = []

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        choices = [
            item["properties"]["kind"]["const"]
            for item in schema["properties"]["decision"]["anyOf"]
        ]
        menus.append(choices)
        if context.frame.tool_calls == 0:
            assert "inspect" in choices and "invoke" in choices
            response = WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
            )
        else:
            assert "inspect" not in choices and "invoke" not in choices
            assert "complete" in choices
            response = WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            )
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(response)))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    issued = advance(runner, frame(max_tool_calls=1))
    done = advance(runner, issued)
    assert done.status == "completed"
    assert done.request.command_id == issued.request.command_id
    assert len(menus) == 2 and len(state["calls"]) == done.tool_calls == 1


def test_completion_step_key_feedback_corrects_through_native_transport_and_runner():
    from fyralis.execution import WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_planning import plan
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, request, setup

    dispatcher, state, _ = setup()
    calls = []

    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        calls.append(context)
        if len(calls) == 1:
            response = WorkDecision(kind="plan", plan=plan())
        elif len(calls) == 2:
            response = WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
            )
        else:
            response = WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            )
        raw = work_wire(response)
        if len(calls) == 3:
            raw["decision"]["step_key"] = "inspect"  # Exact failure family from the live Alpen run.
        if len(calls) == 4:
            assert "complete does not carry step_key" in context.frame.messages[-1]
        (workspace / "company-work-response.json").write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    value = frame(planning_required=True, max_model_calls=4)
    original = value.request
    for _ in range(3):
        value = advance(runner, value)
    assert value.status == "running" and not value.completion_commands
    assert value.model_calls == 3 and len(state["calls"]) == 1
    value = advance(runner, value)
    assert value.status == "completed" and value.model_calls == 4
    assert len(state["calls"]) == 1 and value.request == original


def test_inspection_union_corrects_then_completes_through_native_provider_and_runner(monkeypatch):
    from fyralis.execution import context as context_module

    monkeypatch.setattr(context_module, "INLINE_TOOL_BYTES", 0)
    import pytest
    from pydantic import ValidationError

    from fyralis.execution import WorkRunner
    from fyralis.foundation import FrozenClock
    from tests.execution.test_planning import plan
    from tests.execution.test_runner import advance
    from tests.tools.test_dispatch import NOW, request, setup

    dispatcher, state, _ = setup()
    calls = []
    reference = None

    def transport(command, prompt, workspace, timeout):
        nonlocal reference
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        assert context.tools == ()
        calls.append(context)
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        if len(calls) <= 4:
            choices = schema["properties"]["decision"]["anyOf"]
            inspect = next(
                choice for choice in choices if choice["properties"]["kind"]["const"] == "inspect"
            )
            inspection = inspect["properties"]["inspection"]
            assert {variant["properties"]["mode"]["const"] for variant in inspection["anyOf"]} == {
                "list",
                "read",
            }
        if len(calls) == 1:
            raw = {"kind": "inspect", "inspection": {"mode": "list", "collection": "tools"}}
        elif len(calls) in {2, 3}:
            if len(calls) == 2:
                reference = context.frame.inspection.entries[0]
            else:
                assert context.frame.inspection.feedback.code == "record_changed"
            raw = {
                "kind": "inspect",
                "inspection": {
                    "mode": "read",
                    "collection": "tools",
                    "key": reference.key,
                    "revision": "0" * 64 if len(calls) == 2 else reference.revision,
                    "pointer": "/input_schema",
                },
            }
        elif len(calls) == 4:
            assert "resource_id" in json.loads(context.frame.inspection.text)["properties"]
            raw = WorkDecision(kind="plan", plan=plan()).model_dump(mode="json")
        elif len(calls) == 5:
            raw = WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="read"),
            ).model_dump(mode="json")
        else:
            raw = WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            ).model_dump(mode="json")
        decision = WorkDecision.model_validate_json(json.dumps(raw))
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(decision)))
        return subprocess.CompletedProcess(command, 0, "", "")

    runner = WorkRunner(
        dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=FrozenClock(NOW)
    )
    value = frame(planning_required=True, max_model_calls=6, max_tool_calls=4)
    original = value.request
    for _ in range(6):
        value = advance(runner, value)
    assert value.status == "completed", value.messages
    assert value.model_calls == 6 and value.tool_calls == 4
    assert len(state["calls"]) == 1 and value.request == original
    # The native discriminated contract still refuses fields belonging to the other branch.
    with pytest.raises(ValidationError):
        WorkDecision.model_validate(
            {
                "kind": "inspect",
                "inspection": {"mode": "list", "collection": "tools", "key": "unissued"},
            }
        )
