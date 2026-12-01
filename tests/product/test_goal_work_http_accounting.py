"""Local HTTP receipt accounting; no upstream, credentials, model or company contact."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.providers.pursuit_dispatch import PursuitDispatch, PursuitGatewayAllowance
from scripts import serve_company_preview as preview

RAW = b'{"model":"synthetic","input":"local"}'
GOOD = b'{"usage":{"input_tokens":7,"output_tokens":2}}'


def host(path, **kwargs):
    calls = preview.AskCalls(path, calls=3, **kwargs)
    calls.pursuit_gate = lambda: None
    return calls


@pytest.mark.parametrize("limit", ["contacts", "prompt", "tokens"])
def test_host_allowance_reports_a_typed_pursuit_stop_before_contact(tmp_path, limit):
    calls = preview.AskCalls(tmp_path / "host", calls=1)
    calls.pursuit_gate = lambda: None
    try:
        if limit == "contacts":
            contact = calls.reserve_http(RAW)
            calls.finish_http(contact, GOOD, 200, None)
        else:
            calls.budget = ConversationBudget(
                calls=1,
                input_bytes=1 if limit == "prompt" else 2000,
                input_tokens=1 if limit == "tokens" else 2000,
            )
        before = calls.budget.snapshot()
        with pytest.raises(PursuitDispatchDenied) as denied:
            calls.reserve_http(RAW)
        assert denied.value.error_code == "pursuit_model_limit"
        assert calls.budget.snapshot() == before
        assert len(tuple(calls.directory.glob("call-*-request.json"))) == before["physical_calls"]
    finally:
        calls.close()


def test_known_http_releases_exact_reservation_and_duplicate_is_free(tmp_path):
    calls = host(tmp_path / "host")
    calls.budget = ConversationBudget(calls=3, input_bytes=100_000, input_tokens=2000)
    try:
        contact = calls.reserve_http(RAW)
        assert calls.budget.snapshot()["reserved_input_tokens"] == len(RAW) + 1024
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: calls.finish_http(contact, GOOD, 200, None), range(2)))
        known = calls.budget.snapshot()
        assert known["physical_calls"] == known["reported_turns"] == 1
        assert known["input_tokens"] == 7 and known["reserved_input_tokens"] == 0
        calls.finish_http(contact, GOOD, 200, None)
        assert calls.budget.snapshot() == known
        assert len((calls.directory / "events.jsonl").read_text().splitlines()) == 1
        second = calls.reserve_http(RAW)
        assert second == "2"
        calls.finish_http(second, GOOD, 200, None)
        assert calls.budget.snapshot()["input_tokens"] == 14
    finally:
        calls.close()


@pytest.mark.parametrize(
    "usage",
    [
        {},
        {"output_tokens": 2},
        {"input_tokens": 2},
        {"input_tokens": True, "output_tokens": 2},
        {"input_tokens": -1, "output_tokens": 2},
        {"input_tokens": "7", "output_tokens": 2},
        {"input_tokens": 7, "output_tokens": 2, "input_tokens_details": "invalid"},
    ],
)
def test_incomplete_usage_retains_unknown_hold_in_host_and_gateway(tmp_path, usage):
    raw = json.dumps({"usage": usage}).encode()
    calls = host(tmp_path / "host")
    try:
        contact = calls.reserve_http(RAW)
        calls.finish_http(contact, raw, 200, None)
        assert calls.budget.snapshot()["reserved_input_tokens"] == len(RAW) + 1024
        assert calls.budget.snapshot()["reported_turns"] == 0
        with pytest.raises(PermissionError, match="unknown usage"):
            calls.reserve_http(RAW)
    finally:
        calls.close()
    settlements = []
    now = datetime(2026, 11, 13, tzinfo=UTC)
    scope = PursuitDispatch(
        pursuit_id="local",
        reserve=lambda *a: None,
        settle=lambda *a, **kw: settlements.append(kw),
        allowance=lambda: SimpleNamespace(deadline=now + timedelta(minutes=1)),
        provider_free=False,
        require_live_gate=lambda: None,
    )
    gateway = PursuitGatewayAllowance(
        scope,
        model="synthetic",
        now=lambda: now,
        record_response=lambda *a: None,
        call_timeout=10,
    )
    gateway.finish("local", True, raw, 200, None)
    assert settlements[0]["known"] is False
    # The authoritative unknown contact remains a hold even if its projection is lost.
    (tmp_path / "host" / "blocked.json").unlink()
    restored = host(tmp_path / "host", resume=True)
    try:
        with pytest.raises(PermissionError, match="unknown usage"):
            restored.reserve_http(RAW)
    finally:
        restored.close()


def test_conflicting_completion_preserves_receipt_and_blocks_dispatch(tmp_path):
    calls = host(tmp_path / "host")
    try:
        contact = calls.reserve_http(RAW)
        calls.finish_http(contact, GOOD, 200, None)
        before = (calls.directory / "call-0001-response.json").read_bytes()
        usage = calls.budget.snapshot()
        with pytest.raises(ValueError, match="Conflicting"):
            calls.finish_http(contact, b'{"usage":{"input_tokens":9,"output_tokens":2}}', 200, None)
        assert calls.budget.snapshot() == usage
        assert (calls.directory / "call-0001-response.json").read_bytes() == before
        with pytest.raises(PermissionError):
            calls.reserve_http(RAW)
    finally:
        calls.close()


def test_receipt_before_checkpoint_recovers_once_in_a_fresh_process(tmp_path, monkeypatch):
    path = tmp_path / "host"
    calls = host(path)
    contact = calls.reserve_http(RAW)
    save = calls.save

    def crash(name, value):
        if name == "usage.json":
            raise RuntimeError("after response and journal, before checkpoint")
        return save(name, value)

    monkeypatch.setattr(calls, "save", crash)
    with pytest.raises(RuntimeError, match="before checkpoint"):
        calls.finish_http(contact, GOOD, 200, None)
    calls.close()
    code = """
import json,sys
from pathlib import Path
from scripts.serve_company_preview import AskCalls
c=AskCalls(Path(sys.argv[1]),calls=3,resume=True)
print(json.dumps(c.budget.snapshot()))
c.close()
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    snapshot = json.loads(result.stdout)
    assert snapshot["physical_calls"] == snapshot["reported_turns"] == 1
    assert snapshot["input_tokens"] == 7 and snapshot["reserved_input_tokens"] == 0
    assert len((path / "events.jsonl").read_text().splitlines()) == 1
    restored = host(path, resume=True)
    try:
        restored.finish_http(contact, GOOD, 200, None)
        assert restored.budget.snapshot() == snapshot
    finally:
        restored.close()


def test_checkpoint_before_projection_recovers_without_recounting(tmp_path, monkeypatch):
    calls = host(tmp_path / "host")
    contact = calls.reserve_http(RAW)
    replace = preview.os.replace

    def crash(source, target):
        if str(target).endswith("/usage.json"):
            raise RuntimeError("projection interrupted")
        return replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(preview.os, "replace", crash)
        with pytest.raises(RuntimeError, match="projection interrupted"):
            calls.finish_http(contact, GOOD, 200, None)
    calls.close()
    restored = host(tmp_path / "host", resume=True)
    try:
        snapshot = restored.budget.snapshot()
        assert snapshot["reported_turns"] == 1 and snapshot["input_tokens"] == 7
        assert snapshot["reserved_input_tokens"] == 0
        assert json.loads((restored.directory / "usage.json").read_text()) == snapshot
    finally:
        restored.close()


def test_sibling_response_path_uses_same_settlement_and_preserves_zero_usage(tmp_path):
    calls = host(tmp_path / "host")
    body = {"input": "local", "text": {"format": {"schema": {}}}, "reasoning": {"effort": "medium"}}
    try:
        result = calls._invoke_response(
            body, lambda b: {"usage": {"input_tokens": 0, "output_tokens": 0}}
        )
        assert result["usage"]["input_tokens"] == 0
        snapshot = calls.budget.snapshot()
        assert snapshot["reserved_input_tokens"] == 0 and snapshot["reported_turns"] == 1
        with pytest.raises(TimeoutError):
            calls._invoke_response(body, lambda b: (_ for _ in ()).throw(TimeoutError()))
        assert calls.budget.snapshot()["reserved_input_tokens"] > 0
        with pytest.raises(PermissionError):
            calls._invoke_response(body, lambda b: {})
    finally:
        calls.close()


def test_restart_rejects_inconsistent_authoritative_counters(tmp_path):
    path = tmp_path / "host"
    calls = host(path)
    contact = calls.reserve_http(RAW)
    calls.finish_http(contact, GOOD, 200, None)
    calls.close()
    checkpoint = json.loads((path / "accounting.json").read_text())
    checkpoint["usage"]["input_tokens"] = 0
    (path / "accounting.json").write_text(json.dumps(checkpoint))
    before = (path / "call-0001-response.json").read_bytes()
    with pytest.raises(ValueError, match="differs from its contact receipts"):
        host(path, resume=True)
    assert (path / "call-0001-response.json").read_bytes() == before
