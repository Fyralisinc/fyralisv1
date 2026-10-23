import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.company_trial import CompanyTrialProvider
from fyralis.providers.model_budget import PhysicalCallLimitExceeded, RenderedPromptLimitExceeded
from tests.support.providers_codex_cli import _request


def test_transport_counts_internal_stages_and_enforces_exact_envelope(tmp_path):
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    output = tmp_path / "response.json"
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    calls = []

    def run(command, prompt, workspace, timeout, **kwargs):
        calls.append(prompt)
        kwargs["diagnostic_sink"](
            {
                "cli_event": "turn.completed",
                "usage": {
                    "input_tokens": 42,
                    "cached_input_tokens": 20,
                    "output_tokens": 3,
                },
            }
        )
        Path(command[-1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    model = CompanyTrialProvider(CodexCliConfig(), call_limit=2, character_limit=12, runner=run)
    model._request = _request()
    with pytest.raises(RenderedPromptLimitExceeded):
        model._call(command, "x" * 11, tmp_path, 1)
    assert calls == [] and model.records == []
    model._call(command, "initial", tmp_path, 1)
    model._call(command, "repair", tmp_path, 1)
    with pytest.raises(PhysicalCallLimitExceeded):
        model._call(command, "third", tmp_path, 1)
    assert calls == ["initial", "repair"]
    assert [record.ordinal for record in model.records] == [1, 2]
    assert all(record.reported_input_tokens == 42 for record in model.records)
    assert all(record.reported_cached_input_tokens == 20 for record in model.records)
    assert all(not record.token_counts_are_estimates for record in model.records)


def test_private_review_trace_uses_existing_tool_receipt_hook(tmp_path):
    import json

    model = CompanyTrialProvider(
        CodexCliConfig(),
        call_limit=1,
        character_limit=100,
        artifact_directory=tmp_path / "private",
    )
    event = {
        "event": "state_review_stage",
        "arguments": {"submission": {"response": {"goal_updates": []}}},
        "result": {"settled": True},
    }
    assert model._mcp_tool_result_sink is not None
    model._mcp_tool_result_sink(event)
    path = tmp_path / "private" / "call-001-review.jsonl"
    assert json.loads(path.read_text()) == event
    assert path.stat().st_mode & 0o777 == 0o600
    plain = CompanyTrialProvider(CodexCliConfig(), call_limit=1, character_limit=100)
    assert plain._mcp_tool_result_sink is None


def test_atomic_joint_request_is_metered_and_missing_context_fails_before_transport(
    tmp_path, monkeypatch
):
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args[0], 0)

    model = CompanyTrialProvider(CodexCliConfig(), call_limit=1, character_limit=100,
                                 runner=run)
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    output = tmp_path / "response.json"
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(output))
    with pytest.raises(RuntimeError, match="semantic request context is missing"):
        model._call(command, "prompt", tmp_path, 1)
    assert calls == [] and model.records == []

    request = _request()
    monkeypatch.setattr(CodexCliProvider, "propose_atomic_joint_batch",
                        lambda self, received, *args, **kwargs: received)
    assert model.propose_atomic_joint_batch(request) is request
    assert model._request is request
    monkeypatch.setattr(CodexCliProvider, "review_atomic_joint_proposal",
                        lambda self, received, *args, **kwargs: received)
    assert model.review_atomic_joint_proposal(request, {}, {}) is request
    assert model._request is request
