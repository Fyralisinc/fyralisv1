import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexCliTimeout, codex_cli
from fyralis.providers import codex_transport as transport
from fyralis.providers.codex_transport import _command, _run_process, _safe_progress_event


def test_delayed_stdin_reader_receives_complete_large_utf8_prompt(tmp_path: Path) -> None:
    prompt = "Qualified source text: π and Bitcoin.\n" * 5000
    destination = tmp_path / "received.txt"
    code = (
        "import pathlib,sys,time; time.sleep(1.3); "
        "pathlib.Path(sys.argv[1]).write_text(sys.stdin.read(),encoding='utf-8')"
    )
    completed = _run_process(
        (sys.executable, "-c", code, str(destination)), prompt, tmp_path, 4
    )
    assert completed.returncode == 0
    assert destination.read_text(encoding="utf-8") == prompt


def test_transport_returns_only_confirmed_conversation_metadata(tmp_path: Path) -> None:
    session = "01a0e166-e956-7271-b8b7-10126193b5f2"
    code = (
        "import json; "
        f"print(json.dumps({{'type': 'thread.started', 'thread_id': {session!r}}})); "
        "print(json.dumps({'type': 'item.completed', 'item': "
        "{'type': 'agent_message', 'text': 'private-model-response'}}))"
    )
    completed = _run_process((sys.executable, "-c", code), "private-prompt", tmp_path, 3)
    assert json.loads(completed.stdout) == {"type": "thread.started", "thread_id": session}
    assert "private" not in completed.stdout


def test_timeout_preserves_safe_output_including_shutdown_stderr(tmp_path: Path) -> None:
    events: list[dict[str, object]] = []
    code = """
import json, signal, sys, time
def stop(*args):
    print('network shutdown secret-credential', file=sys.stderr, flush=True)
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
print(json.dumps({'type': 'turn.started', 'text': 'private-prompt'}), flush=True)
print(json.dumps({'type': 'error', 'message': 'reconnecting secret-credential'}), flush=True)
print('429 retrying secret-credential', file=sys.stderr, flush=True)
time.sleep(30)
"""
    with pytest.raises(CodexCliTimeout) as caught:
        _run_process(
            (sys.executable, "-c", code),
            "private-prompt",
            tmp_path,
            0.3,
            diagnostic_sink=events.append,
        )
    diagnostics = caught.value.diagnostics
    assert diagnostics["timeout_seconds"] == 0.3
    assert diagnostics["cli_event_count"] == 2
    assert diagnostics["stderr_bytes"] > 0
    assert "network" in diagnostics["stderr_markers"]
    assert "retrying" in diagnostics["stderr_markers"]
    assert [event["event"] for event in events] == [
        "process_started",
        "cli_progress",
        "cli_progress",
        "process_timeout",
    ]
    assert events[0]["call_id"] == diagnostics["call_id"]
    rendered = json.dumps([events, diagnostics])
    assert "secret-credential" not in rendered
    assert "private-prompt" not in rendered
    assert caught.value.failure_category == "transport_timeout"


def test_progress_is_delivered_before_exit(tmp_path: Path) -> None:
    proceed = tmp_path / "proceed"
    events: list[dict[str, object]] = []

    def sink(event: dict[str, object]) -> None:
        events.append(event)
        if event["event"] == "cli_progress":
            proceed.touch()

    code = f"""
import pathlib, time
print('{{"type":"turn.started"}}', flush=True)
while not pathlib.Path({str(proceed)!r}).exists():
    time.sleep(0.01)
print('{{"type":"turn.completed"}}', flush=True)
"""
    completed = _run_process((sys.executable, "-c", code), "", tmp_path, 3, diagnostic_sink=sink)
    assert completed.returncode == 0
    assert events[-1]["event"] == "process_completed"
    assert events[-1]["cli_event_count"] == 2
    assert len({event["call_id"] for event in events}) == 1


def test_progress_summary_and_log_are_bounded(tmp_path: Path) -> None:
    events: list[dict[str, object]] = []
    code = 'for i in range(200): print(\'{"type":"turn.started"}\')'
    _run_process((sys.executable, "-c", code), "", tmp_path, 3, diagnostic_sink=events.append)
    assert len(events) == 130  # start, at most 128 individual events, terminal summary
    assert events[-1]["cli_event_count"] == 200
    assert len(events[-1]["cli_event_tail"]) == 32


@pytest.mark.parametrize("line", [b"not json", b"[]", b'{"type":[]}', b'{"type":"secret"}'])
def test_unrecognized_progress_is_omitted(line: bytes) -> None:
    assert _safe_progress_event(line) is None


def test_item_payloads_never_enter_safe_progress() -> None:
    assert _safe_progress_event(
        json.dumps(
            {
                "type": "item.completed",
                "item": {
                    "type": "reasoning",
                    "status": "completed",
                    "text": "private reasoning",
                    "id": "secret-id",
                    "command": "secret-command",
                },
            }
        ).encode()
    ) == {
        "cli_event": "item.completed",
        "item_type": "reasoning",
        "item_status": "completed",
    }


@pytest.mark.parametrize(
    "event",
    [
        {"type": "error", "message": "stream failed: Bearer secret-value"},
        {"type": "turn.failed", "error": {"message": "stream failed: Bearer secret-value"}},
        {
            "type": "item.completed",
            "item": {"type": "error", "message": "stream failed: Bearer secret-value"},
        },
    ],
)
def test_all_error_envelopes_preserve_redacted_details(event: dict[str, object]) -> None:
    result = _safe_progress_event(json.dumps(event).encode())
    assert result is not None
    assert result["error_message"] == "stream failed: [redacted authorization]"
    assert "secret-value" not in json.dumps(result)


def test_diagnostic_excerpt_redacts_credentials_before_bounding() -> None:
    text = 'api_key="private-value" password=private-password '
    text += "https://user:private-password@example.test/path?token=private-query "
    text += "sk-private-key eyJheader.payload.signature secret-credential "
    text += "x" * 3_000
    excerpt = transport._redacted_diagnostic_text(text)
    assert len(excerpt) == 2_000
    assert "private" not in transport._redacted_diagnostic_text(text[:250])
    assert "secret-credential" not in transport._redacted_diagnostic_text(text[:250])


def test_progress_preserves_correlation_and_usage_without_content() -> None:
    assert _safe_progress_event(b'{"type":"thread.started","thread_id":"thread-123"}') == {
        "cli_event": "thread.started",
        "thread_id": "thread-123",
    }
    result = _safe_progress_event(
        json.dumps(
            {
                "type": "turn.completed",
                "response_id": "resp-123",
                "text": "private content",
                "usage": {"input_tokens": 10, "output_tokens": 2, "unknown": "private"},
            }
        ).encode()
    )
    assert result == {
        "cli_event": "turn.completed",
        "response_id": "resp-123",
        "usage": {"input_tokens": 10, "output_tokens": 2},
    }


def test_sink_failure_terminates_child(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    code = f"""
import os, pathlib, time
pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))
print('{{"type":"turn.started"}}', flush=True)
time.sleep(30)
"""

    def sink(event: dict[str, object]) -> None:
        if event["event"] == "cli_progress":
            raise RuntimeError("log unavailable")

    with pytest.raises(RuntimeError, match="log unavailable"):
        _run_process((sys.executable, "-c", code), "", tmp_path, 3, diagnostic_sink=sink)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)


@pytest.mark.parametrize("stage", ["semantic", "structured"])
def test_injected_runner_timeout_retains_safe_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(
            command, timeout, output=b"private", stderr=b"network secret-token"
        )

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    monkeypatch.setattr(provider, "render_prompt", lambda request: "test")
    monkeypatch.setattr(codex_cli, "_strict_output_schema", lambda request: {})
    with pytest.raises(CodexCliTimeout) as caught:
        if stage == "semantic":
            provider.deliberate(SimpleNamespace())
        else:
            provider._run_structured_stage(
                prompt="test", schema={}, stage_slug="test", response_label="test"
            )
    assert caught.value.diagnostics["stderr_markers"] == ["network"]
    assert "secret-token" not in json.dumps(caught.value.diagnostics)
    command = _command(CodexCliConfig(), tmp_path, tmp_path / "schema", tmp_path / "response")
    assert "--json" in command
    assert "--output-last-message" in command


def test_idle_heartbeat_keeps_the_original_deadline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "_DIAGNOSTIC_HEARTBEAT_SECONDS", 0.5)
    events: list[dict[str, object]] = []
    start = time.monotonic()
    with pytest.raises(CodexCliTimeout):
        _run_process(
            (sys.executable, "-c", "import time; time.sleep(30)"),
            "",
            tmp_path,
            1.2,
            diagnostic_sink=events.append,
        )
    assert time.monotonic() - start < 2.5
    assert [event["event"] for event in events] == [
        "process_started",
        "process_waiting",
        "process_timeout",
    ]


def test_fragmented_utf8_json_event_is_recorded_once(tmp_path: Path) -> None:
    events: list[dict[str, object]] = []
    payload = '{"type":"turn.started","text":"caf\u00e9"}\n'.encode()
    cut = payload.index(b"\xc3") + 1
    code = f"""
import sys, time
sys.stdout.buffer.write({payload[:cut]!r})
sys.stdout.flush()
time.sleep(1.1)
sys.stdout.buffer.write({payload[cut:]!r})
sys.stdout.flush()
"""
    _run_process((sys.executable, "-c", code), "", tmp_path, 3, diagnostic_sink=events.append)
    assert events[-1]["cli_event_count"] == 1
    assert len([event for event in events if event["event"] == "cli_progress"]) == 1
    assert "caf" not in json.dumps(
        [{k: v for k, v in event.items() if k != "call_id"} for event in events]
    )


def test_completed_mcp_rejection_is_counted_without_raw_material():
    value = _safe_progress_event(
        json.dumps(
            {
                "type": "item.completed",
                "item": {
                    "type": "mcp_tool_call",
                    "id": "call-1",
                    "tool": "apply_identity_decisions",
                    "status": "completed",
                    "arguments": {"private": "source text"},
                    "result": {
                        "structured_content": {
                            "status": "rejected",
                            "unfinished_source": "S2",
                            "pending_sources": ["S2", "S3"],
                            "accepted": ["S1"],
                            "error": "mention quote is absent from trigger",
                            "context": "private source text",
                        }
                    },
                },
            }
        ).encode()
    )
    assert value["submission_status"] == "rejected"
    assert value["unfinished_source"] == "S2" and value["tool_call_id"] == "call-1"
    assert "private" not in json.dumps(value)


def test_opt_in_native_record_preserves_messages_beyond_progress_cap(tmp_path: Path) -> None:
    content: list[dict[str, object]] = []
    diagnostics: list[dict[str, object]] = []
    code = """
import json
for i in range(140):
    print(json.dumps({'type': 'item.completed', 'item': {
        'id': str(i), 'type': 'agent_message', 'text': 'authorized explanation'}}))
print(json.dumps({'type': 'item.completed', 'item': {
    'type': 'reasoning', 'text': 'excluded reasoning'}}))
print(json.dumps({'type': 'item.completed', 'item': {
    'type': 'mcp_tool_call', 'arguments': {'seed_id': 's'}, 'result': {'status': 'rejected'}}}))
"""
    _run_process(
        (sys.executable, "-c", code),
        "authorized request",
        tmp_path,
        3,
        diagnostic_sink=diagnostics.append,
        interaction_sink=content.append,
    )
    assert content[0]["event"] == "native_request"
    assert content[0]["prompt"] == "authorized request"
    assert len(content) == 142
    assert content[-1]["item"]["arguments"] == {"seed_id": "s"}
    assert content[-1]["item"]["result"] == {"status": "rejected"}
    assert [event["item"]["id"] for event in content[1:-1]] == [str(i) for i in range(140)]
    assert "excluded reasoning" not in json.dumps(content)
    assert "authorized" not in json.dumps(diagnostics)
