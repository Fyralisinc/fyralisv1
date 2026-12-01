import json

import pytest

from tests.support import simulated_founder_journey as journey
from tests.support.simulated_founder_journey import run


def test_actual_app_context_handles_large_real_answer_without_serialized_citations():
    from fyralis.product.ask import ProductAskRequest

    text = (
        "The scope decision is still needed. "
        + ("background detail " * 800)
        + "Lena has not accepted security."
    )
    answer = {"segments": [{"text": text}], "answer": "CITATION_SERIALIZATION " * 2000}
    context = journey.conversation_context(journey.ASK, answer)
    assert "The scope decision is still needed." in context
    assert "Lena has not accepted security." in context
    assert "Middle omitted" in context
    assert "CITATION_SERIALIZATION" not in context
    ProductAskRequest(question="Why?", message_text="Why?", message_context=context)


def test_simulated_source_learning_goal_ask_complete_native_journey(connection_factory, tmp_path):
    result = run(connection_factory, tmp_path / "journey")
    assert result["passed"]
    assert result["work_enabled"] is False
    assert result["batches"][0] == 20
    assert (
        result["usage"]["physical_calls"] > 0
    )  # Counted authored transport contacts, not real models.


def test_private_saved_answer_survives_native_access_withdrawal_and_restoration(
    connection_factory, tmp_path
):
    import asyncio

    from tests.product.test_unified_ask import ask

    directory = tmp_path / "access"
    directory.mkdir()
    source = journey.ingest(connection_factory, directory / "sources")
    holder = {}
    ledger = journey.CheckedCalls(
        directory / "calls", calls=4, runner=lambda *a, **kw: holder["model"].transport(*a, **kw)
    )
    try:
        model = journey.ControlledAuthor(ledger)
        holder["model"] = model
        env = journey.environment(connection_factory, directory, source, model)
        app = env.host()
        headers = journey.login(app)
        peer = journey.login(app, True)
        answer = asyncio.run(
            ask(
                app,
                headers,
                {
                    "request_id": "access-question",
                    "question": journey.PRIVATE_ASK,
                    "message_text": journey.PRIVATE_ASK,
                    "goal_id": env.goal.goal_id,
                    "goal_version_id": env.goal.version_id,
                },
            )
        )
        before = ledger.budget.snapshot()["physical_calls"]
        journey.access_roundtrip(env, app, headers, peer, source, {"private": answer}, directory)
        assert ledger.budget.snapshot()["physical_calls"] == before
    finally:
        ledger.close()


@pytest.mark.parametrize(
    "condition", ["missing", "failed", "foreign_profile", "changed_runtime", "incomplete"]
)
def test_live_proof_gate_refuses_before_dispatch_and_allowance_reservation(
    tmp_path, monkeypatch, condition
):
    current = {"runtime": "current", "corpus": "fixture", "profile": {"calls": 24}}
    monkeypatch.setattr(journey, "fingerprint", lambda: current)
    path = tmp_path / "proof.json"
    value = {
        "lane": "provider_free",
        "passed": True,
        "fingerprint": current,
        "checks": dict.fromkeys(journey.REQUIRED_CHECKS, True),
    }
    if condition == "incomplete":
        value["checks"].pop("cold_recovery")
    if condition == "failed":
        value["passed"] = False
    if condition == "foreign_profile":
        value["fingerprint"] = {**current, "profile": {"calls": 99}}
    if condition == "changed_runtime":
        value["fingerprint"] = {**current, "runtime": "old"}
    if condition != "missing":
        path.write_text(json.dumps(value))
    calls = []
    ledger = journey.CheckedCalls(
        tmp_path / "calls",
        calls=24,
        gate=journey.PassingPreflight(path),
        runner=lambda *a, **kw: calls.append(True),
    )
    try:
        with pytest.raises((RuntimeError, FileNotFoundError)):
            ledger.invoke()
        assert ledger.budget.snapshot()["physical_calls"] == 0
        assert calls == []
    finally:
        ledger.close()


def test_matching_proof_reaches_only_the_explicit_transport(tmp_path, monkeypatch):
    current = {"runtime": "current", "corpus": "fixture", "profile": {"calls": 24}}
    monkeypatch.setattr(journey, "fingerprint", lambda: current)
    path = tmp_path / "proof.json"
    path.write_text(
        json.dumps(
            {
                "lane": "provider_free",
                "passed": True,
                "fingerprint": current,
                "checks": dict.fromkeys(journey.REQUIRED_CHECKS, True),
            }
        )
    )
    calls = []
    monkeypatch.setattr(
        journey, "_run_process", lambda *a, **kw: calls.append(a) or "known response"
    )
    assert journey.PassingPreflight(path).invoke("only-this-request") == "known response"
    assert calls == [("only-this-request",)]
