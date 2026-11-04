"""Retained live inquiry repair must reach transport without unrelated Goal authority."""

import json
import subprocess
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticToolName, SemanticTurnRequest
from fyralis.semantic_loop.runtime import _compact_object_state_repair_turn


def test_inquiry_only_repair_renders_and_parses_without_state_targets():
    original = SemanticTurnRequest.model_validate_json(
        (Path(__file__).parent / "fixtures/outcome_inquiry_repair.json").read_text()
    )
    request = _compact_object_state_repair_turn(original)
    assert not request.object_state_target_handles
    assert SemanticToolName.UPDATE_GOAL not in request.allowed_tools
    assert SemanticToolName.LOOKUP_GOALS not in request.allowed_tools
    assert request.repair_scope.frozen_siblings == original.repair_scope.frozen_siblings
    assert request.repair_scope.invalid_calls == original.repair_scope.invalid_calls
    assert request.repair_scope.allowed_replacement_tools == request.allowed_tools
    calls = []

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert '"update_goal"' not in json.dumps(schema)
        calls.append(prompt)
        replacements = [
            {
                "tool": "resolve_investigation",
                "investigation": call.investigation.token,
                "reason": call.reason,
                "evidence_handles": [h.token for h in call.evidence_handles],
                "durability": "local_only",
                "represented_by": None,
            }
            for call in request.repair_scope.invalid_calls
        ]
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"calls": replacements})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    response = CodexCliProvider(CodexCliConfig(), runner=runner).deliberate(request)
    assert len(calls) == 1
    assert len(response.calls) == 2
    assert all(c.durability.value == "local_only" for c in response.calls)
