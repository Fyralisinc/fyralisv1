"""Native repairs preserve the exact conversation and existing transport gates."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.codex_cli import _native_repair_prompt
from fyralis.providers.codex_transport import _command
from tests.support.providers_native_belief_search import native_turn

SESSION = "01a0e166-e956-7271-b8b7-10126193b5f2"


@pytest.mark.parametrize("cursor_delta", [{}, {"objects": {"upsert": [{"object": "h_owner"}]}}])
def test_terminal_identity_delta_is_delivered_once_even_after_cursor_advances(cursor_delta):
    delta = {"objects": {"upsert": [{"object": "h_owner"}]}}
    prompt = _native_repair_prompt(
        {
            "settled": False,
            "identity_result": {
                "context_delta": delta,
                "pending_decisions": {"S1": {"proposals": ["already in conversation"]}},
            },
        },
        cursor_delta,
    )
    payload = json.loads(prompt.split("NATIVE FINAL PROPOSAL REPAIR\n", 1)[1])
    assert payload["context_delta"] == delta
    assert "context_delta" not in payload["rejection"]["identity_result"]
    assert "pending_decisions" not in payload["rejection"]["identity_result"]
    assert prompt.count("h_owner") == 1


@pytest.mark.parametrize("continue_conversation", [False, True])
def test_exact_session_resume_preserves_schema_tools_and_transport_policy(
    tmp_path, continue_conversation
):
    commands = []
    environments = []

    def transport(command, prompt, workspace, timeout, environment, abort):
        commands.append(command)
        environments.append(environment)
        assert timeout == 600
        abort()
        return subprocess.CompletedProcess(
            command, 0, json.dumps({"type": "thread.started", "thread_id": SESSION}) + "\n", ""
        )

    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600),
        tool_runner=transport,
    )
    command = _command(provider.config, tmp_path, tmp_path / "schema", tmp_path / "response")
    with provider._search_runner(
        native_turn(), lambda _: None, continue_conversation=continue_conversation
    ) as runner:
        runner(command, "first", tmp_path, 600)
        runner(command, "correct the locator", tmp_path, 600)
    assert commands[0][1:2] == ("exec",)
    assert ("--ephemeral" in commands[0]) != continue_conversation
    assert commands[1][1:3] == (
        ("exec", "resume") if continue_conversation else ("exec", "--ephemeral")
    )
    assert (SESSION in commands[1]) == continue_conversation
    assert "--last" not in commands[1]
    for cmd in commands:
        assert cmd[cmd.index("--output-schema") + 1] == str(tmp_path / "schema")
        assert cmd[cmd.index("--model") + 1] == "gpt-6-sol"
        assert 'model_reasoning_effort="high"' in cmd
        assert 'approval_policy="never"' in cmd
        assert "shell_tool" in cmd and "unified_exec" in cmd
    if continue_conversation:
        assert 'sandbox_mode="read-only"' in commands[1]
        assert "--cd" not in commands[1] and "--sandbox" not in commands[1]
    assert environments[0] == environments[1]


def test_no_confirmed_session_never_falls_back_to_a_new_conversation(tmp_path):
    calls = []

    def transport(command, *args):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    command = _command(provider.config, tmp_path, Path("schema"), Path("response"))
    with provider._search_runner(
        native_turn(), lambda _: None, continue_conversation=True
    ) as runner:
        runner(command, "first", tmp_path, 600)
        with pytest.raises(CodexCliProtocolError, match="no confirmed conversation"):
            runner(command, "repair", tmp_path, 600)
    assert len(calls) == 1


def test_resume_cannot_switch_to_another_conversation(tmp_path):
    calls = []

    def transport(command, *args):
        calls.append(command)
        session = SESSION if len(calls) == 1 else "01a0e166-e956-7271-b8b7-10126193b5f3"
        return subprocess.CompletedProcess(
            command, 0, json.dumps({"type": "thread.started", "thread_id": session}) + "\n", ""
        )

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    command = _command(provider.config, tmp_path, Path("schema"), Path("response"))
    with provider._search_runner(
        native_turn(), lambda _: None, continue_conversation=True
    ) as runner:
        runner(command, "first", tmp_path, 600)
        with pytest.raises(CodexCliProtocolError, match="changed conversation"):
            runner(command, "repair", tmp_path, 600)
