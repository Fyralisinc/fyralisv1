"""Existing custom transport records public CLI tool results, not private reasoning."""

import json
import sys

import pytest

from fyralis.providers.codex_transport import _run_process
from scripts.serve_company_preview import AskCalls
from tests.support.blockscout_semantics import case


def run_child(tmp_path, *, omit_interactions=False):
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text('{"type":"object"}')
    entry = next(v for v in case()["observations"] if v["entry_version_id"] == "S78")
    item = {
        "id": "material-op",
        "type": "mcp_tool_call",
        "server": "local-fixture",
        "tool": "read_learning_material",
        "status": "completed",
        "result": {"structured_content": {"entries": [entry]}},
    }
    tool_event = json.dumps({"type": "item.completed", "item": item})
    # A local Python child emits the real transport protocol. No model executable,
    # provider service, source DB or inference is involved.
    code = (
        "import json,sys;from pathlib import Path;"
        "Path(sys.argv[sys.argv.index('--output-last-message')+1]).write_text('{\"status\":\"completed\"}');"
        + f"print({tool_event!r},flush=True);"
        + "print(json.dumps({'type':'item.completed','item':{'type':'reasoning',"
        "'text':'PRIVATE_REASONING_SENTINEL'}}),flush=True);"
        + "print(json.dumps({'type':'turn.completed','usage':{'input_tokens':1234,"
        "'cached_input_tokens':1000,'output_tokens':10}}),flush=True)"
    )
    command = (
        sys.executable,
        "-c",
        code,
        "--output-schema",
        str(schema),
        "--output-last-message",
        str(response),
    )

    def transport(*args, **kwargs):
        if omit_interactions:
            # Counterfactual is the precise old omission, with accounting intact.
            kwargs.pop("interaction_sink", None)
        return _run_process(*args, **kwargs)

    calls = AskCalls(tmp_path / "ledger", calls=1, runner=transport)
    try:
        result = calls.invoke(
            command, "Operating function with source-qualified partial progress", tmp_path, 5
        )
        assert result.returncode == 0
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_input_calls"] == 1
        assert usage["input_tokens"] == 1234 and usage["cached_input_tokens"] == 1000
        assert usage["unknown_input_calls"] == usage["in_flight_calls"] == 0
        text = (calls.directory / "events.jsonl").read_text()
        assert "PRIVATE_REASONING_SENTINEL" not in text
        events = [json.loads(v) for v in text.splitlines()]
        return events, item, usage
    finally:
        calls.close()


def assert_capture(events, expected):
    captured = [e for e in events if e.get("event") == "native_mcp_tool_call"]
    assert len(captured) == 1, "completed client tool result must be recorded"
    assert captured[0]["item"] == expected
    assert captured[0]["physical_call_ordinal"] == 1
    assert any(e["event"] == "native_request" for e in events)
    assert (
        "publicly exposed"
        in captured[0]["item"]["result"]["structured_content"]["entries"][0]["statement"]
    )


def test_custom_ask_transport_keeps_exact_public_material_and_original_accounting(tmp_path):
    events, item, _ = run_child(tmp_path)
    assert sum(e["event"] == "native_mcp_tool_call" for e in events) == 1
    assert_capture(events, item)


def test_old_interaction_sink_omission_fails_the_capture_oracle(tmp_path):
    events, item, _ = run_child(tmp_path, omit_interactions=True)
    assert not any(e["event"] == "native_mcp_tool_call" for e in events)
    with pytest.raises(AssertionError, match="client tool result must be recorded"):
        assert_capture(events, item)
