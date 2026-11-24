"""Contact admission precedes new preparation, not already-admitted native correction."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    ConversationBudget,
    ConversationUsage,
    stage_contact_minimum,
)
from scripts.serve_company_preview import AskCalls
from tests.app.test_rebased_participation_sources import (
    test_rebased_missing_pursuit_original_gets_read_and_unchanged_proposal_revalidates as _rebase,
)


def _budget(reason):
    budget = ConversationBudget(
        calls=1 if reason == "calls" else 3,
        input_bytes=1000,
        input_tokens=100,
    )
    ordinal = budget.begin_call("prior contact", b"{}")
    if reason == "resumed_inflight":
        restored = ConversationBudget(calls=3, input_bytes=1000, input_tokens=100)
        restored.usage = ConversationUsage(**budget.snapshot())
        return restored
    if reason == "unknown":
        budget.finish_call(ordinal)
        return budget
    if reason == "bytes":
        budget.observe({"event": "mcp_response_body", "ordinal": ordinal, "bytes": 1001})
    budget.observe(
        {
            "event": "provider_completed",
            "ordinal": ordinal,
            "usage": {"input_tokens": 100 if reason == "tokens" else 0},
        }
    )
    return budget


def _atomic_loop(budget, *, candidate=False, review=None):
    stages, turns = [], []

    def preflight(stage):
        stages.append(stage)
        budget.require_calls(stage_contact_minimum(stage, goals=True, correction=True), stage)

    def turn():
        turns.append(True)
        return object()

    runner = object.__new__(SharedIdentityBatchRunner)
    runner.model = SimpleNamespace(
        preflight_stage=preflight,
        propose_atomic_joint_batch=lambda *a, **k: pytest.fail("Unaffordable author dispatched"),
        review_atomic_joint_proposal=review,
    )
    runner.app = SimpleNamespace(
        semantic_loop=SimpleNamespace(
            initial_investigation_catalog=lambda request: {"complete": True, "items": []},
        )
    )
    runner._admit_atomic_native = lambda *a, **k: {"published": True}
    session = SimpleNamespace(
        tenant=TenantId("tenant-a"),
        _context_preparation=("stamp", SimpleNamespace(request=object())),
        inquiry_lookup_ids=set(),
        save_recovery=lambda: None,
        turn=turn,
        fence=lambda: None,
        state_draft={
            "atomic_joint_status": "candidate" if candidate else "rejected",
            "attempt": 1,
            "proposal": {"identity_batch": None, "response": {}},
            "feedback": {"code": "joint_response_invalid", "targets": [{"kind": "goal_row"}]},
        },
    )
    return runner, session, stages, turns


def _run_loop(runner, session):
    return runner._run_atomic_native(
        session,
        [],
        None,
        (),
        "owner",
        lambda callback: callback,
        lambda: None,
    )


@pytest.mark.parametrize("reason", ["calls", "unknown", "resumed_inflight", "bytes", "tokens"])
def test_atomic_retry_refuses_before_preparing_a_new_turn(reason):
    budget = _budget(reason)
    before = budget.snapshot()
    runner, session, stages, turns = _atomic_loop(budget)
    with pytest.raises(ConversationAllowanceExceeded):
        _run_loop(runner, session)
    assert stages == ["atomic-joint-batch"]
    assert turns == []
    assert budget.snapshot() == before


@pytest.mark.parametrize("reason", ["calls", "unknown", "resumed_inflight"])
def test_saved_candidate_admission_needs_no_new_contact(reason):
    budget = _budget(reason)
    before = budget.snapshot()
    runner, session, stages, turns = _atomic_loop(budget, candidate=True)
    assert _run_loop(runner, session) == {"published": True}
    assert stages == turns == []
    assert budget.snapshot() == before


def test_local_correction_uses_its_actual_one_contact_minimum():
    budget = ConversationBudget(calls=2, input_bytes=1000, input_tokens=100)
    prior = budget.begin_call("prior author", b"{}")
    budget.observe({"event": "provider_completed", "ordinal": prior, "usage": {"input_tokens": 0}})

    class ContactAdmitted(Exception):
        pass

    def review(*args, **kwargs):
        ordinal = budget.begin_call("permitted correcting author", b"{}")
        budget.observe(
            {
                "event": "provider_completed",
                "ordinal": ordinal,
                "usage": {"input_tokens": 0},
            }
        )
        raise ContactAdmitted

    runner, session, stages, turns = _atomic_loop(budget, review=review)
    with pytest.raises(ContactAdmitted):
        _run_loop(runner, session)
    assert stages == ["atomic-joint-proposal-review"]
    assert turns == [True]
    assert budget.snapshot()["physical_calls"] == 2
    assert budget.snapshot()["unknown_input_calls"] == budget.snapshot()["in_flight_calls"] == 0


@pytest.mark.parametrize("failure", [RuntimeError, GeneratorExit])
def test_unknown_dispatch_receipt_survives_reload_and_blocks_preparation(tmp_path, failure):
    def transport(*args, **kwargs):
        raise failure("interrupted admitted contact")

    calls = AskCalls(tmp_path / "ledger", calls=2, runner=transport)
    provider = CodexCliProvider(
        CodexCliConfig(), runner=calls.invoke, stage_preflight=calls.stage_preflight
    )
    with pytest.raises(failure, match="interrupted admitted contact"):
        provider._run_structured_stage(
            prompt="source-grounded author",
            schema={"type": "object"},
            stage_slug="atomic-joint-batch",
            response_label="author",
        )
    calls.close()
    saved = json.loads((tmp_path / "ledger/usage.json").read_text())
    assert saved["physical_calls"] == saved["unknown_input_calls"] == 1
    assert saved["in_flight_calls"] == 0
    assert (tmp_path / "ledger/call-0001-failure.json").is_file()
    restored = AskCalls(tmp_path / "ledger", calls=2, runner=transport, resume=True)
    try:
        denied = CodexCliProvider(
            CodexCliConfig(), runner=restored.invoke, stage_preflight=restored.stage_preflight
        )
        with pytest.raises(ConversationAllowanceExceeded) as error:
            denied.preflight_stage("atomic-joint-batch")
        assert error.value.error_code == "conversation_unknown_input_usage"
        assert restored.budget.snapshot() == saved
        assert len(list(Path(restored.directory).glob("call-*-request.json"))) == 1
    finally:
        restored.close()


@pytest.mark.parametrize("malformed_first", [False, True])
def test_rebased_contacts_and_settled_recovery_share_the_original_finite_budget(
    monkeypatch,
    malformed_first,
):
    budget = ConversationBudget(
        calls=4 + int(malformed_first),
        input_bytes=10000,
        input_tokens=100,
    )
    run = SharedIdentityBatchRunner._run_rebased
    stages = []

    def bounded(runner, session, cards):
        model = runner.model

        def preflight(stage):
            stages.append(stage)
            budget.require_calls(1, stage)

        model.preflight_stage = preflight
        if hasattr(model, "calls"):
            author = model.rebased_identity_turn

            def contact(*args, **kwargs):
                ordinal = budget.begin_call("scripted rebased author", b"{}")
                try:
                    result = author(*args, **kwargs)
                    budget.observe(
                        {
                            "event": "provider_completed",
                            "ordinal": ordinal,
                            "usage": {"input_tokens": 0},
                        }
                    )
                    return result
                finally:
                    budget.finish_call(ordinal)

            model.rebased_identity_turn = contact
        return run(runner, session, cards)

    monkeypatch.setattr(SharedIdentityBatchRunner, "_run_rebased", bounded)
    _rebase(monkeypatch, malformed_first)
    assert stages == ["rebased-identity-turn"] * (4 + int(malformed_first))
    assert budget.snapshot()["physical_calls"] == 4 + int(malformed_first)
    assert budget.snapshot()["unknown_input_calls"] == budget.snapshot()["in_flight_calls"] == 0
