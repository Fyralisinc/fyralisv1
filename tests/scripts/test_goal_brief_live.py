"""Qualification allowances must stop before an unauthorized physical transport."""

import json

import pytest

from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from scripts.qualify_goal_brief_live import Calls, save


def test_fresh_eight_call_allowance_rejects_ninth_before_transport(tmp_path, monkeypatch):
    save(
        tmp_path / "budget.json",
        {
            "max_physical_calls": 8,
            "status": "prepared",
            "reservations": [],
            "usage": ConversationBudget(
                calls=8, input_bytes=32_000_000, input_tokens=2_000_000
            ).snapshot(),
        },
    )
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    response = tmp_path / "response.json"
    response.write_text("{}")
    transports = []

    def transport(*args, **kwargs):
        transports.append(True)

    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", transport)
    calls = Calls(tmp_path, "eight-call-authority")
    command = ["unused", "--output-schema", str(schema), "--output-last-message", str(response)]
    for _ in range(8):
        calls.invoke(command, "authorized injected transport", tmp_path, 1)
    with pytest.raises(ConversationAllowanceExceeded):
        calls.invoke(command, "unauthorized ninth transport", tmp_path, 1)
    ledger = json.loads((tmp_path / "budget.json").read_text())
    assert len(transports) == len(ledger["reservations"]) == ledger["usage"]["physical_calls"] == 8
