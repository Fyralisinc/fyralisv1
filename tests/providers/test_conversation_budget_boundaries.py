"""Actual native/API ledger boundaries, with local/injected provider-free transports."""

import json
import subprocess
import sys

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from scripts.serve_company_preview import AskCalls

BODY = {
    "input": "fixture",
    "reasoning": {"effort": "low"},
    "text": {"format": {"schema": {"type": "object"}}},
}


@pytest.mark.parametrize("usage", [None, {}, {"input_tokens": None}, {"output_tokens": 4}])
def test_missing_api_usage_is_preserved_and_cannot_dispatch_after_restart(tmp_path, usage):
    path = tmp_path / "ledger"
    calls = AskCalls(path, calls=3)
    response = {"output": [], "usage": usage}
    assert calls.invoke_response(BODY, lambda _: response) == response
    usage_before = calls.budget.snapshot()
    assert usage_before["input_tokens"] is None
    assert usage_before["unknown_input_calls"] == 1
    assert usage_before["reserved_input_tokens"] > 0
    assert json.loads((path / "call-0001-response.json").read_text()) == response
    assert json.loads((path / "budget-status.json").read_text())["reason"] == (
        "conversation_unknown_input_usage"
    )
    calls.close()
    original = (path / "usage.json").read_bytes()
    resumed = AskCalls(path, calls=3, resume=True)
    with pytest.raises(ConversationAllowanceExceeded, match="usage is unknown"):
        resumed.invoke_response(BODY, lambda _: pytest.fail("Unknown spend cannot be retried"))
    assert resumed.budget.snapshot() == usage_before
    assert (path / "usage.json").read_bytes() == original
    resumed.close()


def test_explicit_api_zero_is_known_and_does_not_block_legal_next_work(tmp_path):
    calls = AskCalls(tmp_path / "ledger", calls=2)
    for value in (0, 4):
        response = {"output": [], "usage": {"input_tokens": value, "output_tokens": 0}}
        assert calls.invoke_response(BODY, lambda _, response=response: response) == response
    assert calls.budget.snapshot()["input_tokens"] == 4
    assert calls.budget.snapshot()["unknown_input_calls"] == 0
    assert calls.budget.snapshot()["reported_input_calls"] == 2
    assert calls.budget.snapshot()["reserved_input_tokens"] == 0
    calls.close()


def test_api_cancellation_keeps_charge_request_failure_and_reservation_across_restart(tmp_path):
    path = tmp_path / "ledger"
    calls = AskCalls(path, calls=2)

    def stopped(_):
        raise KeyboardInterrupt("cancelled after reservation")

    with pytest.raises(KeyboardInterrupt):
        calls.invoke_response(BODY, stopped)
    assert (path / "call-0001-request.json").is_file()
    assert json.loads((path / "call-0001-failure.json").read_text())["type"] == "KeyboardInterrupt"
    before = calls.budget.snapshot()
    calls.close()
    resumed = AskCalls(path, calls=2, resume=True)
    with pytest.raises(ConversationAllowanceExceeded):
        resumed.invoke_response(BODY, lambda _: pytest.fail("Cancellation cannot renew authority"))
    assert resumed.budget.snapshot() == before
    resumed.close()


@pytest.mark.parametrize("lane", ["native", "api"])
@pytest.mark.parametrize("failure", [KeyboardInterrupt, RuntimeError, None])
def test_ask_receipt_fault_never_replaces_primary_error_or_loses_inmemory_charge(
    tmp_path,
    monkeypatch,
    lane,
    failure,
):
    primary = failure("primary failure") if failure is not None else None
    armed = False
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("fixture", "--output-schema", str(schema), "--output-last-message", str(response))

    def send(*args, **kwargs):
        nonlocal armed
        response.write_text('{"checkpoint":"retained"}')
        armed = True
        if primary is not None:
            raise primary
        return subprocess.CompletedProcess(command, 0) if lane == "native" else {"output": []}

    ledger = AskCalls(tmp_path / "ledger", calls=2, runner=send)
    original_save = ledger.save

    def faulted_save(name, value):
        if armed:
            raise OSError("receipt disk unavailable")
        original_save(name, value)

    monkeypatch.setattr(ledger, "save", faulted_save)
    try:
        with pytest.raises(type(primary) if primary is not None else OSError) as caught:
            if lane == "native":
                ledger.invoke(command, "native", tmp_path, 1)
            else:
                ledger.invoke_response(BODY, send)
        if primary is not None:
            assert caught.value is primary
            assert any("receipt also failed: OSError" in note for note in primary.__notes__)
        assert ledger.budget.snapshot()["physical_calls"] == 1
        assert ledger.budget.snapshot()["in_flight_calls"] == 0
        assert ledger.budget.snapshot()["unknown_input_calls"] == 1
        with pytest.raises(ConversationAllowanceExceeded):
            ledger.budget.begin_call("cannot spend again", b"{}")
    finally:
        ledger.close()


def test_native_ledger_retains_checkpoint_when_a_completed_process_has_no_input_report(tmp_path):
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("fixture", "--output-schema", str(schema), "--output-last-message", str(response))

    def send(*args, **kwargs):
        response.write_text('{"checkpoint":"retained"}')
        return subprocess.CompletedProcess(command, 0)

    ledger = AskCalls(tmp_path / "ledger", calls=2, runner=send)
    assert ledger.invoke(command, "native task", tmp_path, 1).returncode == 0
    assert json.loads((ledger.directory / "call-0001-response.json").read_text()) == {
        "text": response.read_text()
    }
    with pytest.raises(ConversationAllowanceExceeded):
        ledger.invoke(command, "unapproved automatic fallback", tmp_path, 1)
    assert ledger.budget.snapshot()["physical_calls"] == 1
    ledger.close()


def test_unavailable_native_process_settles_without_leaving_an_active_reservation(tmp_path):
    budget = ConversationBudget(calls=2, input_bytes=100, input_tokens=100)
    ordinal = budget.begin_call("native", b"{}")
    with pytest.raises(FileNotFoundError):
        _run_process(
            (str(tmp_path / "absent-executable"),),
            "native",
            tmp_path,
            1,
            diagnostic_sink=lambda event: budget.observe(
                {
                    **event,
                    "physical_call_ordinal": ordinal,
                }
            ),
        )
    assert budget.snapshot()["unknown_input_calls"] == 1
    assert budget.snapshot()["in_flight_calls"] == 0


@pytest.mark.parametrize("shutdown_report", [False, True])
def test_native_interruption_preserves_final_usage_when_reported_and_holds_when_unknown(
    tmp_path,
    shutdown_report,
):
    budget = ConversationBudget(calls=2, input_bytes=100, input_tokens=100)
    budget.begin_call("native", b"{}")
    events = []

    def observe(event):
        events.append(event)
        budget.observe(event)

    def abort():
        if any(e.get("cli_event") == "turn.started" for e in events):
            raise KeyboardInterrupt("caller stopped native process")

    code = """
import json,signal,sys,time
def stopped(*args):
    if REPORT:
        print(json.dumps({'type':'turn.completed','usage':{'input_tokens':7}}),flush=True)
    sys.exit(0)
signal.signal(signal.SIGTERM,stopped)
print(json.dumps({'type':'turn.started'}),flush=True)
time.sleep(30)
""".replace("REPORT", repr(shutdown_report))
    with pytest.raises(KeyboardInterrupt):
        _run_process(
            (sys.executable, "-c", code),
            "native",
            tmp_path,
            3,
            diagnostic_sink=observe,
            abort=abort,
        )
    assert events[-1]["event"] == "process_interrupted"
    assert budget.snapshot()["in_flight_calls"] == 0
    assert budget.snapshot()["unknown_input_calls"] == (0 if shutdown_report else 1)
    assert budget.snapshot()["input_tokens"] == (7 if shutdown_report else None)


@pytest.mark.parametrize("contacts", [1, 2])
def test_personal_author_preflight_requires_its_mandatory_review_before_contact(tmp_path, contacts):
    invoked = []

    def transport(command, prompt, workspace, timeout, **kwargs):
        invoked.append(prompt)
        path = command[command.index("--output-last-message") + 1]
        from pathlib import Path

        Path(path).write_text('{"completed":true}')
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
        return subprocess.CompletedProcess(command, 0)

    ledger = AskCalls(tmp_path / "ledger", calls=contacts, runner=transport)
    provider = CodexCliProvider(
        CodexCliConfig(),
        runner=ledger.invoke,
        tool_runner=ledger.invoke,
        stage_preflight=ledger.stage_preflight,
    )
    schema = {
        "type": "object",
        "properties": {"completed": {"const": True}},
        "required": ["completed"],
        "additionalProperties": False,
    }

    def author():
        return provider._run_structured_stage(
            prompt="source-backed personal author",
            schema=schema,
            stage_slug="person-goals-prepare",
            response_label="personal author",
        )

    if contacts == 1:
        with pytest.raises(ConversationAllowanceExceeded, match="requires at least 2"):
            author()
        assert invoked == [] and ledger.budget.snapshot()["physical_calls"] == 0
        assert not list(ledger.directory.glob("call-*-request.json"))
    else:
        assert json.loads(author()) == {"completed": True}
        reviewed = provider._run_structured_stage(
            prompt="independent personal review",
            schema=schema,
            stage_slug="person-goals-review",
            response_label="personal review",
        )
        assert json.loads(reviewed) == {"completed": True}
        assert len(invoked) == ledger.budget.snapshot()["physical_calls"] == 2
        assert ledger.budget.snapshot()["unknown_input_calls"] == 0
    ledger.close()
