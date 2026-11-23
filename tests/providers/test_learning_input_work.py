"""Production accounting with saved counters and local processes, never inference.

The compact trace preserves only accounting metadata, not company evidence. It is derived
from the immutable full Alpen session; real-model semantics/cost after a fix remain unproven.
"""

import json
import sys
from copy import deepcopy

import pytest

from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from scripts.serve_company_preview import AskCalls

SAVED_EVENTS_SHA256 = "078e4439e150cada668a6c2cc0c024dc1657bf57d5e218200d1524aac640b233"
SAVED_USAGE = {
    "cached_input_tokens": 3601920,
    "in_flight_calls": 0,
    "input_tokens": 3726386,
    "mcp_response_bytes": 843862,
    "output_bytes": 0,
    "output_tokens": 12740,
    "physical_calls": 1,
    "prompt_bytes": 145493,
    "reasoning_output_tokens": 3151,
    "reported_input_calls": 1,
    "reported_turns": 1,
    "reserved_input_tokens": 0,
    "response_schema_bytes": 142,
    "unknown_input_calls": 0,
}
# Kind, measured value, and original optional physical-call ordinal. No semantic payload.
ACCOUNTING_TRACE = (
    ("start", "5f9510cc-379b-4c3e-9f93-f9df9dbee924", 1),
    ("body", 382, None),
    ("body", 0, None),
    ("body", 0, None),
    ("body", 179302, None),
    ("body", 0, None),
    ("body", 45, None),
    ("body", 74009, None),
    ("body", 0, None),
    ("tool", "item_2", 1),
    ("body", 45, None),
    ("body", 46949, None),
    ("body", 0, None),
    ("tool", "item_3", 1),
    ("body", 13414, None),
    ("body", 0, None),
    ("tool", "item_4", 1),
    ("body", 307, None),
    ("body", 0, None),
    ("tool", "item_5", 1),
    ("body", 45, None),
    ("body", 83192, None),
    ("body", 0, None),
    ("tool", "item_6", 1),
    ("body", 45, None),
    ("body", 15504, None),
    ("body", 0, None),
    ("tool", "item_7", 1),
    ("body", 9225, None),
    ("body", 0, None),
    ("tool", "item_9", 1),
    ("body", 307, None),
    ("body", 0, None),
    ("tool", "item_10", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 40921, None),
    ("body", 0, None),
    ("tool", "item_11", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 5370, None),
    ("body", 0, None),
    ("tool", "item_12", 1),
    ("body", 45, None),
    ("body", 11563, None),
    ("body", 0, None),
    ("tool", "item_13", 1),
    ("body", 8331, None),
    ("body", 0, None),
    ("tool", "item_14", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 386, None),
    ("body", 0, None),
    ("tool", "item_15", 1),
    ("body", 45, None),
    ("body", 71797, None),
    ("body", 0, None),
    ("tool", "item_17", 1),
    ("body", 4436, None),
    ("body", 0, None),
    ("tool", "item_18", 1),
    ("body", 45, None),
    ("body", 3619, None),
    ("body", 0, None),
    ("tool", "item_19", 1),
    ("body", 37449, None),
    ("body", 0, None),
    ("body", 45, None),
    ("tool", "item_20", 1),
    ("body", 4367, None),
    ("body", 0, None),
    ("body", 4425, None),
    ("body", 0, None),
    ("body", 1872, None),
    ("body", 0, None),
    ("body", 4258, None),
    ("body", 0, None),
    ("tool", "item_21", 1),
    ("tool", "item_22", 1),
    ("tool", "item_23", 1),
    ("tool", "item_24", 1),
    ("body", 45, None),
    ("body", 45686, None),
    ("body", 0, None),
    ("tool", "item_25", 1),
    ("body", 2768, None),
    ("body", 0, None),
    ("body", 2881, None),
    ("body", 0, None),
    ("body", 6858, None),
    ("body", 0, None),
    ("tool", "item_26", 1),
    ("tool", "item_27", 1),
    ("tool", "item_28", 1),
    ("body", 45, None),
    ("body", 4446, None),
    ("body", 0, None),
    ("tool", "item_29", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 76908, None),
    ("body", 0, None),
    ("tool", "item_30", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 19227, None),
    ("body", 0, None),
    ("tool", "item_31", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 51019, None),
    ("body", 0, None),
    ("tool", "item_33", 1),
    ("body", 6858, None),
    ("body", 0, None),
    ("body", 4367, None),
    ("body", 0, None),
    ("tool", "item_34", 1),
    ("tool", "item_35", 1),
    ("body", 45, None),
    ("body", 45, None),
    ("body", 199, None),
    ("body", 0, None),
    ("tool", "item_36", 1),
    ("body", 0, None),
    (
        "usage",
        {
            "cached_input_tokens": 3601920,
            "input_tokens": 3726386,
            "output_tokens": 12740,
            "reasoning_output_tokens": 3151,
        },
        1,
    ),
    ("finish", "5f9510cc-379b-4c3e-9f93-f9df9dbee924", 1),
)
REPEATED_PREPARATION_JSON_BYTES = 50279
REPEATED_PREPARATION_WITHOUT_UNCHANGED_SCHEMAS_BYTES = 3640


def saved_accounting_events():
    for kind, value, ordinal in ACCOUNTING_TRACE:
        event = {} if ordinal is None else {"physical_call_ordinal": ordinal}
        if kind == "body":
            event.update(event="mcp_response_body", bytes=value)
        elif kind == "start":
            event.update(event="process_started", call_id=value)
        elif kind == "tool":
            event.update(
                event="cli_progress",
                cli_event="item.completed",
                item_type="mcp_tool_call",
                tool_call_id=value,
            )
        elif kind == "usage":
            event.update(event="cli_progress", cli_event="turn.completed", usage=deepcopy(value))
        else:
            event.update(event="process_interrupted", call_id=value)
        yield event


def test_saved_total_is_exact_once_and_context_work_is_not_backend_usage():
    budget = ConversationBudget(calls=1, input_bytes=20_000_000, input_tokens=2_000_000)
    budget.begin_call(
        "p" * SAVED_USAGE["prompt_bytes"], b"s" * SAVED_USAGE["response_schema_bytes"]
    )
    first_excess = None
    for event in saved_accounting_events():
        before = budget.snapshot()
        budget.observe(event)
        if event.get("usage"):
            assert before["input_tokens"] is None
            known = budget.snapshot()
            budget.observe(event)
            assert budget.snapshot() == known
        try:
            budget.check_observed_input_bytes()
        except ConversationAllowanceExceeded as error:
            if first_excess is None:
                first_excess = (event["event"], event.get("cli_event"), error.error_code)
    budget.finish_call(1)
    assert budget.snapshot() == SAVED_USAGE
    assert first_excess == ("cli_progress", "turn.completed", "conversation_input_tokens_exhausted")
    work = budget.admission_status()["native_context_work"]
    assert work["completed_tool_operations"] == 32
    assert work["delivered_context_bytes"] == 145_493 + 142 + 843_862
    assert work["cumulative_tool_context_bytes"] == 23_129_807
    assert work["is_backend_token_usage"] is False
    assert work["unattributed_context_bytes"] == 0
    assert budget.snapshot()["input_tokens"] == 3_726_386
    assert budget.snapshot()["cached_input_tokens"] == 3_601_920


def test_saved_duplicate_contract_volume_does_not_imply_a_token_guarantee():
    # Measured over the same saved semantic JSON. This is not a claim about changed
    # backend tokens or a full wire envelope: those request-level receipts do not exist.
    removed = REPEATED_PREPARATION_JSON_BYTES - REPEATED_PREPARATION_WITHOUT_UNCHANGED_SCHEMAS_BYTES
    assert REPEATED_PREPARATION_JSON_BYTES == 50_279
    assert removed > 46_581
    assert REPEATED_PREPARATION_WITHOUT_UNCHANGED_SCHEMAS_BYTES < 4_000
    # The duplicate arrives at operation2. Its text would remain in the cumulative
    # context for that and each of the30 later MCP operations, even though bodies vary.
    retained_text_opportunities = 31
    assert removed * retained_text_opportunities > 1_400_000


def command_files(tmp_path, tokens):
    schema = tmp_path / "schema.json"
    schema.write_text('{"type":"object"}')
    response = tmp_path / "response.json"
    marker = tmp_path / "checkpoint.json"
    usage = {
        "input_tokens": tokens,
        "cached_input_tokens": max(0, tokens - 1000),
        "output_tokens": 10,
    }
    code = (
        "import json,sys;from pathlib import Path;"
        "Path(sys.argv[sys.argv.index('--output-last-message')+1]).write_text('{\"status\":\"completed\"}');"
        + f"Path({str(marker)!r}).write_text('{{\"saved\":true}}');"
        + "print(json.dumps({'type':'item.completed','item':{'id':'test-op','type':'mcp_tool_call',"
        "'server':'local-fixture','tool':'submit','status':'completed'}}),flush=True);"
        + f"print(json.dumps({{'type':'turn.completed','usage':{usage!r}}}),flush=True)"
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
    return command, marker


def test_real_ask_calls_success_keeps_accounting_and_work_diagnostics(tmp_path):
    def local_transport(command, prompt, workspace, timeout, **kwargs):
        kwargs["diagnostic_sink"]({"event": "mcp_response_body", "bytes": 40})
        return _run_process(command, prompt, workspace, timeout, **kwargs)

    command, marker = command_files(tmp_path, 1234)
    calls = AskCalls(tmp_path / "ledger", calls=1, runner=local_transport)
    try:
        result = calls.invoke(command, "bounded input", tmp_path, 5)
        assert result.returncode == 0
        assert json.loads(marker.read_text()) == {"saved": True}
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_input_calls"] == 1
        assert usage["input_tokens"] == 1234
        assert usage["in_flight_calls"] == usage["unknown_input_calls"] == 0
        assert json.loads((tmp_path / "ledger/usage.json").read_text()) == usage
        work = json.loads((tmp_path / "ledger/budget-status.json").read_text())[
            "native_context_work"
        ]
        assert work["completed_tool_operations"] == 1 and work["is_backend_token_usage"] is False
        assert (tmp_path / "ledger/call-0001-response.json").exists()
    finally:
        calls.close()


def test_real_ask_calls_late_overrun_preserves_committed_work_and_blocks_retry(tmp_path):
    command, marker = command_files(tmp_path, 3_726_386)
    calls = AskCalls(tmp_path / "ledger", calls=2)
    try:
        with pytest.raises(ConversationAllowanceExceeded) as error:
            calls.invoke(command, "bounded input", tmp_path, 5)
        assert error.value.error_code == "conversation_input_tokens_exhausted"
        assert json.loads(marker.read_text()) == {"saved": True}
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_input_calls"] == 1
        assert usage["input_tokens"] == 3_726_386
        assert usage["in_flight_calls"] == usage["unknown_input_calls"] == 0
        failure = json.loads((tmp_path / "ledger/call-0001-failure.json").read_text())
        assert failure["type"] == "ConversationAllowanceExceeded"
        with pytest.raises(ConversationAllowanceExceeded):
            calls.invoke(command, "unapproved retry", tmp_path, 5)
        assert calls.budget.snapshot() == usage
        assert not (tmp_path / "ledger/call-0002-request.json").exists()
    finally:
        calls.close()


def test_resumed_host_marks_previous_context_work_unmeasured(tmp_path):
    command, _marker = command_files(tmp_path, 1234)
    directory = tmp_path / "ledger"
    first = AskCalls(directory, calls=2)
    try:
        assert first.invoke(command, "bounded input", tmp_path, 5).returncode == 0
        saved = first.budget.snapshot()
    finally:
        first.close()
    restarted = AskCalls(directory, calls=2, resume=True)
    try:
        assert restarted.budget.snapshot() == saved
        work = restarted.budget.admission_status()["native_context_work"]
        assert work["scope"] == "current_host_only"
        assert work["prior_calls_unmeasured"] == 1
        assert work["complete"] is False
        assert work["delivered_context_bytes"] == 0
        assert work["is_backend_token_usage"] is False
        assert json.loads((directory / "usage.json").read_text()) == saved
    finally:
        restarted.close()


def test_parallel_untagged_bytes_keep_actual_charge_but_cannot_claim_complete_work():
    budget = ConversationBudget(calls=3, input_bytes=10000, input_tokens=1000)
    first = budget.begin_call("first", b"{}")
    second = budget.begin_call("second", b"{}")
    budget.observe({"event": "mcp_response_body", "bytes": 25})
    budget.observe({"event": "mcp_response_body", "bytes": 30, "physical_call_ordinal": second})
    work = budget.admission_status()["native_context_work"]
    assert work["scope"] == "current_host_only"
    assert work["unattributed_context_bytes"] == 25
    assert work["complete"] is False
    assert work["delivered_context_bytes"] == len("first{}second{}") + 30
    assert budget.snapshot()["mcp_response_bytes"] == 55
    assert budget.snapshot()["input_tokens"] is None
    budget.finish_call(first)
    budget.finish_call(second)
