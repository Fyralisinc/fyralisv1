import json
import subprocess
from pathlib import Path

import pytest

from fyralis.entity_resolution import (
    AmbiguityCaseId,
    CodexLunaEntityResolutionAdjudicator,
    LLMEntityCandidate,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
)
from fyralis.objects import ObjectKind


def _request() -> LLMEntityResolutionRequest:
    return LLMEntityResolutionRequest(
        ambiguity_case_id=AmbiguityCaseId("case-1"),
        mention_text="Maya Chan",
        local_context="Maya Chan approved the release.",
        candidate_kinds=(ObjectKind.PERSON,),
        candidates=(
            LLMEntityCandidate(
                local_candidate_id="candidate-001",
                authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
                object_kind=ObjectKind.PERSON,
                display_name="Maya Chen",
                evidence_reasons=("fuzzy_alias:920000",),
            ),
        ),
    )


def test_codex_adjudicator_locks_luna_and_parses_structured_output() -> None:
    commands: list[tuple[str, ...]] = []
    prompts: list[str] = []
    output = LLMEntityResolutionOutput(
        category=LLMEntityResolutionCategory.EXISTING_OBJECT,
        selected_local_candidate_id="candidate-001",
        possible_kinds=(ObjectKind.PERSON,),
        rationale="The name differs by one character and the kind matches.",
    )

    def runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout_seconds: float,
    ) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        prompts.append(prompt)
        assert timeout_seconds == 120.0
        schema_index = command.index("--output-schema") + 1
        schema = json.loads(Path(command[schema_index]).read_text(encoding="utf-8"))
        assert schema["required"] == list(schema["properties"])
        assert schema["additionalProperties"] is False
        response_index = command.index("--output-last-message") + 1
        Path(command[response_index]).write_text(output.model_dump_json(), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    adjudicator = CodexLunaEntityResolutionAdjudicator(
        executable="/test/codex",
        runner=runner,
    )

    assert adjudicator.adjudicate(_request()) == output
    assert adjudicator.model_id == "codex/gpt-5.6-luna"
    assert len(adjudicator.model_digest) == 64
    assert commands[0][commands[0].index("--model") + 1] == "gpt-5.6-luna"
    assert commands[0][commands[0].index("--sandbox") + 1] == "read-only"
    serialized = json.dumps(prompts)
    assert "candidate-001" in serialized
    assert "object_id" not in serialized


def test_codex_adjudicator_fails_closed_when_cli_fails() -> None:
    def runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout_seconds: float,
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout_seconds
        return subprocess.CompletedProcess(command, 1, "", "model rejected")

    adjudicator = CodexLunaEntityResolutionAdjudicator(
        executable="/test/codex",
        runner=runner,
    )

    with pytest.raises(RuntimeError, match="status 1"):
        adjudicator.adjudicate(_request())
