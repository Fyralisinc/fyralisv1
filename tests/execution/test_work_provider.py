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
