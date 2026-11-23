"""A denied signal is safe only after reaping normal exit and proving the whole group absent."""

import json
import os
import signal
import sys
from contextlib import suppress

import pytest

from fyralis.providers import codex_transport as transport
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import SemanticHostDefect


@pytest.mark.parametrize("denied_signal", [signal.SIGTERM, signal.SIGKILL], ids=["term", "kill"])
@pytest.mark.parametrize("mode", ["gone", "live_group", "nonzero", "missing_usage", "host_fault"])
def test_cleanup_permission_requires_reaped_normal_parent_and_absent_group(
    tmp_path, monkeypatch, denied_signal, mode
):
    response, schema, release = (
        tmp_path / name for name in ("response.json", "schema.json", "exit")
    )
    schema.write_text(
        json.dumps({"type": "object", "properties": {}, "additionalProperties": False})
    )
    script = r"""
import json,os,signal,subprocess,sys,time
from pathlib import Path
if LIVE:
    subprocess.Popen([sys.executable,'-c',
                      'import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);'
                      'time.sleep(60)'],
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
signal.signal(signal.SIGTERM,lambda *_:None)
Path(RESPONSE).write_text('{}')
event={'type':'turn.completed'}
if REPORT:event['usage']={'input_tokens':37,'output_tokens':2}
print(json.dumps(event),flush=True)
while not Path(RELEASE).exists():time.sleep(.01)
sys.exit(17 if NONZERO else 0)
"""
    bindings = {
        "LIVE": mode == "live_group",
        "RESPONSE": str(response),
        "RELEASE": str(release),
        "REPORT": mode != "missing_usage",
        "NONZERO": mode == "nonzero",
    }
    script = "\n".join(f"{k}={v!r}" for k, v in bindings.items()) + "\n" + script
    command = (
        sys.executable,
        "-c",
        script,
        "--output-schema",
        str(schema),
        "--output-last-message",
        str(response),
    )
    real_signal, denied, observed, fault = (
        os.killpg,
        PermissionError(1, "recorded cleanup denial"),
        [],
        [],
    )

    def send(group, number):
        observed.append(number)
        if number == denied_signal:
            release.touch()  # Child cooperates normally; no privilege or signal fallback.
            raise denied
        return real_signal(group, number)

    monkeypatch.setattr(transport.os, "killpg", send)
    budget = ConversationBudget(calls=2, input_bytes=100000, input_tokens=100000)
    ordinal = budget.begin_call("prompt", b"{}", input_token_reservation=100)
    events = []

    def event(value):
        events.append(value)
        budget.observe(value)
        if mode == "host_fault" and value.get("cli_event") == "turn.completed":
            fault.append(True)

    def abort():
        if fault:
            raise SemanticHostDefect("Original native fault remains authoritative")

    try:
        if mode in {"live_group", "nonzero"}:
            with pytest.raises(PermissionError) as caught:
                transport._run_process(
                    command, "prompt", tmp_path, 5, diagnostic_sink=event, abort=abort
                )
            assert caught.value is denied
        elif mode == "host_fault":
            with pytest.raises(SemanticHostDefect, match="Original native fault"):
                transport._run_process(
                    command, "prompt", tmp_path, 5, diagnostic_sink=event, abort=abort
                )
        else:
            result = transport._run_process(
                command, "prompt", tmp_path, 5, diagnostic_sink=event, abort=abort
            )
            assert result.returncode == 0 and json.loads(response.read_text()) == {}
            assert 0 in observed  # Independent whole-group absence check, not parent poll alone.
        assert denied_signal in observed
    finally:
        budget.finish_call(ordinal)
        for item in events:
            if item["event"] == "process_started":
                with suppress(ProcessLookupError):
                    real_signal(item["pid"], signal.SIGKILL)
    usage = budget.snapshot()
    assert usage["physical_calls"] == 1 and usage["in_flight_calls"] == 0
    assert usage["unknown_input_calls"] == (1 if mode == "missing_usage" else 0)
    assert usage["reported_input_calls"] == (0 if mode == "missing_usage" else 1)
