import json
import subprocess

from fyralis.execution import WorkContext, WorkDecision
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from tests.execution.test_runner import frame


def test_work_transport_closes_schema_and_exposes_only_typed_decision(tmp_path):
    def runner(command, prompt, workspace, timeout):
        assert "WORK_CONTEXT_JSON" in prompt
        assert "reason=human_decision is only" in prompt
        assert "uses reason=external_event, including a human" in prompt
        assert "wait rather\nthan repeatedly polling unchanged history" in prompt
        assert "kind=complete with current confirmed evidence records a READY" in prompt
        assert "Each new wait episode needs a fresh key" in prompt
        assert "continue its next action rather than planning again" in prompt
        assert "Historical messages are an audit trail" in prompt
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())

        def check(value):
            if isinstance(value, dict):
                assert "default" not in value
                if value.get("type") == "object":
                    assert set(value["required"]) == set(value["properties"])
                    assert value["additionalProperties"] is False
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)

        check(schema)
        assert "--ignore-user-config" in command and "shell_tool" in command
        response = WorkDecision(kind="complete", evidence_commands=("confirmed",))
        (workspace / "company-work-response.json").write_text(response.model_dump_json())
        return subprocess.CompletedProcess(command, 0, "", "")

    model = CodexWorkModel(CodexCliConfig(), runner=runner)
    result = model.next(WorkContext(frame=frame(), tools=()))
    assert result.evidence_commands == ("confirmed",)


def test_completion_step_key_feedback_corrects_through_native_transport_and_runner():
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
        raw = response.model_dump(mode="json")
        if len(calls) == 3:
            raw["step_key"] = "inspect"  # Exact failure family from the live Alpen run.
        if len(calls) == 4:
            assert "step_key must be null for plan and complete" in context.frame.messages[-1]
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
