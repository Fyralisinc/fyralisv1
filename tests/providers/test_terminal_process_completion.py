"""Completed inference and final output must not depend on cooperative CLI shutdown."""

import json
import os
import sys
import time
from threading import Event, Thread

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import CodexCliTimeout, _run_process
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from fyralis.semantic_loop import SemanticHostDefect


def test_valid_terminal_response_stops_a_lingering_process_without_losing_usage(tmp_path):
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text(
        json.dumps(
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {"answer": {"const": "source-backed"}},
                "required": ["answer"],
            }
        )
    )
    script = """
import json,sys,time
from pathlib import Path
Path(sys.argv[sys.argv.index('--output-last-message')+1]).write_text(
    json.dumps({'answer':'source-backed'}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':123,'output_tokens':7}}),flush=True)
time.sleep(60)
"""
    command = (
        sys.executable,
        "-c",
        script,
        "--output-schema",
        str(schema),
        "--output-last-message",
        str(response),
    )
    events = []
    started = time.monotonic()
    result = _run_process(command, "", tmp_path, 3, diagnostic_sink=events.append)
    assert result.returncode == 0 and time.monotonic() - started < 3
    assert json.loads(response.read_text()) == {"answer": "source-backed"}
    assert any(e.get("usage", {}).get("input_tokens") == 123 for e in events)
    assert not any(e["event"] == "process_timeout" for e in events)
    pid = next(e["pid"] for e in events if e["event"] == "process_started")
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def _command(tmp_path, mode):
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text(
        json.dumps(
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {"ok": {"const": True}},
                "required": ["ok"],
            }
        )
    )
    if mode == "stale":
        response.write_text('{"ok":true}')
    script = """
import json,os,subprocess,sys,time
from pathlib import Path
mode=MODE
response=Path(sys.argv[sys.argv.index('--output-last-message')+1])
if mode not in ('stale','missing','delayed'):
    response.write_text('not json' if mode=='invalid_json' else
                        '{"ok":false}' if mode=='invalid_schema' else '{"ok":true}')
if mode!='missing_terminal':
    print(json.dumps({'type':'turn.completed'}),flush=True)
if mode=='failed_turn':
    print(json.dumps({'type':'turn.failed','error':{'message':'inference failed'}}),flush=True)
if mode=='next_turn':
    print(json.dumps({'type':'turn.started'}),flush=True)
if mode=='nonzero':
    sys.exit(17)
if mode=='delayed':
    time.sleep(.2)
    response.write_text('{"ok":true}')
if mode=='inherited_pipe':
    child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
    Path(CHILD_PID).write_text(str(child.pid))
    sys.exit(0)
time.sleep(60)
""".replace("MODE", repr(mode)).replace("CHILD_PID", repr(str(tmp_path / "child.pid")))
    return (
        sys.executable,
        "-c",
        script,
        "--output-schema",
        str(schema),
        "--output-last-message",
        str(response),
    )


@pytest.mark.parametrize(
    "mode",
    [
        "stale",
        "missing",
        "invalid_json",
        "invalid_schema",
        "missing_terminal",
        "failed_turn",
        "next_turn",
    ],
)
def test_terminal_event_does_not_admit_missing_stale_invalid_or_unfinished_output(tmp_path, mode):
    events = []
    with pytest.raises(CodexCliTimeout):
        _run_process(_command(tmp_path, mode), "", tmp_path, 0.3, diagnostic_sink=events.append)
    assert not any(e["event"] == "process_completed" for e in events)


@pytest.mark.parametrize("mode", ["delayed", "inherited_pipe"])
def test_final_response_can_arrive_after_terminal_event_and_pipe_eof_is_not_completion(
    tmp_path,
    mode,
):
    events = []
    result = _run_process(_command(tmp_path, mode), "", tmp_path, 3, diagnostic_sink=events.append)
    assert result.returncode == 0
    assert any(e.get("completion_source") == "validated_terminal_response" for e in events)
    assert json.loads((tmp_path / "response.json").read_text()) == {"ok": True}
    if mode == "inherited_pipe":
        pid = int((tmp_path / "child.pid").read_text())
        for _ in range(20):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("Inherited pipe holder survived terminal process cleanup")


def test_known_nonzero_exit_is_not_converted_to_success(tmp_path):
    result = _run_process(_command(tmp_path, "nonzero"), "", tmp_path, 3)
    assert result.returncode == 17


def test_terminal_response_does_not_override_a_host_fault(tmp_path):
    events, fault = [], [False]

    def observe(event):
        events.append(event)
        if event.get("cli_event") == "turn.completed":
            fault[0] = True

    def abort():
        if fault[0]:
            raise SemanticHostDefect("Native publication readback failed")

    with pytest.raises(SemanticHostDefect):
        _run_process(
            _command(tmp_path, "valid"), "", tmp_path, 3, diagnostic_sink=observe, abort=abort
        )
    assert not any(e["event"] == "process_completed" for e in events)


def test_completed_inference_without_usage_keeps_accounting_held(tmp_path):
    budget = ConversationBudget(calls=2, input_bytes=10000, input_tokens=10000)
    ordinal = budget.begin_call("prompt", b"{}", input_token_reservation=100)
    try:
        result = _run_process(
            _command(tmp_path, "valid"), "", tmp_path, 3, diagnostic_sink=budget.observe
        )
        assert result.returncode == 0
    finally:
        budget.finish_call(ordinal)
    held = budget.snapshot()
    assert held["unknown_input_calls"] == 1 and held["in_flight_calls"] == 0
    assert held["reserved_input_tokens"] == 100 and held["input_tokens"] is None
    with pytest.raises(ConversationAllowanceExceeded):
        budget.begin_call("unsafe retry", b"{}")
    assert budget.snapshot() == held


def test_unobserved_native_host_fault_surfaces_after_callback_settlement():
    started, errors = Event(), []
    worker = None
    try:
        with (
            pytest.raises(SemanticHostDefect, match="late native fault"),
            CodexSearchMcpServer(
                None,
                learning_pass_tools={"prepare_learning_question": lambda _: {}},
            ) as server,
        ):

            def callback():
                try:
                    with server._execution_lock:
                        started.set()
                        server._abort_host_defect(SemanticHostDefect("late native fault"))
                except Exception as error:
                    errors.append(error)

            worker = Thread(target=callback)
            worker.start()
            assert started.wait(2)
            # A provider can already have a terminal response while its native
            # callback is settling. No polling abort has observed this fault.
    finally:
        if worker is not None:
            worker.join(2)
            assert not worker.is_alive()
    assert len(errors) == 1
