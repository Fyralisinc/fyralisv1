"""Provider-free response to the current Ask routing contact."""

import json
import subprocess
from pathlib import Path

from jsonschema import validate

from fyralis.execution import AskTurnIntent
from fyralis.providers.ask_turn import ASK_TURN_GUIDANCE


def ask_turn_packet(prompt):
    if not prompt.startswith(ASK_TURN_GUIDANCE):
        return None
    packet = json.loads(prompt.rsplit("\n", 1)[-1])
    assert isinstance(packet["message"], str) and isinstance(packet["context"], dict)
    return packet


def answer_ask_turn(command, packet, callbacks, *, route="answer"):
    assert packet["message"].strip()
    schema_path = Path(command[command.index("--output-schema") + 1])
    wire = AskTurnIntent(route=route).model_dump(mode="json")
    validate(wire, json.loads(schema_path.read_text()))
    abort = callbacks.get("abort")
    if abort is not None:
        abort()
    Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
    event = {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}
    diagnostics = callbacks.get("diagnostic_sink")
    if diagnostics is not None:
        diagnostics(
            {"event": "cli_progress", "cli_event": "turn.completed", "usage": event["usage"]}
        )
    return subprocess.CompletedProcess(command, 0, json.dumps(event) + "\n", "")
