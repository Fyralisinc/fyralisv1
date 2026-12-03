"""Native contact budgets guard preparation while admitted correction and recovery finish."""

import json
from pathlib import Path

import pytest

from fyralis.app.shared_identity_batch import (
    SharedIdentityBatchRunner,
    _AtomicJointRejected,
    _BatchSession,
)
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from scripts.serve_company_preview import AskCalls
from tests.app.test_author_only_assimilation import OneNativeAuthor, _case, _cold, _rows
from tests.providers.test_assimilation_contact_budget import _budget
from tests.support.app_shared_identity_batch import CONFIG


class BudgetAuthor(OneNativeAuthor):
    def __init__(self, directory, *, correction):
        super().__init__(correction=correction)
        self.ledger = AskCalls(directory, calls=1, runner=self.recorded_transport)
        self._runner = self._tool_runner = self.ledger.invoke
        self._stage_preflight = self.ledger.stage_preflight

    def recorded_transport(self, command, prompt, workspace, timeout, **kwargs):
        result = super().transport(
            command,
            prompt,
            workspace,
            timeout,
            kwargs["child_environment"],
            kwargs["abort"],
        )
        kwargs["diagnostic_sink"](
            {
                "event": "provider_completed",
                "usage": {"input_tokens": 0},
            }
        )
        return result


@pytest.mark.parametrize("mode", ["atomic", "shared", "rebased"])
def test_known_unaffordable_fresh_contact_does_no_source_or_state_preparation(
    connection_factory,
    tenant,
    monkeypatch,
    mode,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    budget = _budget("calls")
    model = OneNativeAuthor()
    if mode == "shared":
        model.supports_atomic_joint_submission = False
        model.supports_identity_selectors = False
    model._stage_preflight = lambda stage: budget.require_calls(1, stage)
    runner = SharedIdentityBatchRunner(
        app,
        model,
        CONFIG,
        execution_mode="rebased" if mode == "rebased" else "native",
    )

    def forbidden(*args, **kwargs):
        pytest.fail("An unaffordable fresh contact prepared source/State context")

    monkeypatch.setattr(runner, "_nominate_initial_sources", forbidden)
    monkeypatch.setattr(runner, "prepare_context", forbidden)
    monkeypatch.setattr(app.retrieval, "bootstrap", forbidden)
    before = budget.snapshot()
    with pytest.raises(ConversationAllowanceExceeded):
        runner.run(viewer, ids)
    assert budget.snapshot() == before
    assert model.contacts == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone() == (0,)


@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "saved-candidate"])
def test_one_admitted_native_contact_corrects_and_cold_recovers_with_exhausted_budget(
    connection_factory,
    tenant,
    tmp_path,
    interrupt,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant, correction=True)
    model = BudgetAuthor(tmp_path / "ledger", correction=True)

    def fault(phase):
        if interrupt and phase == "after_state_commit":
            raise RuntimeError("publication interrupted after contact closed")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    try:
        if interrupt:
            with pytest.raises(RuntimeError, match="publication interrupted"):
                runner.run(viewer, ids)
        else:
            assert runner.run(viewer, ids).acknowledged
        assert model.contacts == 1
        spent = model.ledger.budget.snapshot()
        assert spent["physical_calls"] == 1
        assert spent["unknown_input_calls"] == spent["in_flight_calls"] == 0
        assert len(list(Path(model.ledger.directory).glob("call-*-request.json"))) == 1
    finally:
        model.ledger.close()

    resumed = AskCalls(
        tmp_path / "ledger",
        calls=1,
        resume=True,
        runner=lambda *a, **k: pytest.fail("Recovery contacted a provider"),
    )
    try:
        cold = _cold(connection_factory)
        cold.model._stage_preflight = resumed.stage_preflight
        result = cold.run(viewer, ids)
        assert result.acknowledged and result.batch.status.value == "complete"
        assert resumed.budget.snapshot() == spent
        before = _rows(connection_factory)
        replay = _cold(connection_factory)
        replay.model._stage_preflight = resumed.stage_preflight
        assert replay.run(viewer, ids).replayed
        assert _rows(connection_factory) == before
        assert resumed.budget.snapshot() == spent
    finally:
        resumed.close()


def test_rejected_contact_and_durable_retry_refuse_before_rebuilding_context(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    model = BudgetAuthor(tmp_path / "ledger", correction=False)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    rejected = []
    turn = _BatchSession.turn
    bootstrap = app.retrieval.bootstrap

    def guarded_turn(*args, **kwargs):
        assert not rejected, "Denied next contact rebuilt State"
        return turn(*args, **kwargs)

    def guarded_bootstrap(*args, **kwargs):
        assert not rejected, "Denied next contact rebuilt source context"
        return bootstrap(*args, **kwargs)

    def reject(*args, **kwargs):
        rejected.append(True)
        raise _AtomicJointRejected(
            {
                "code": "joint_response_invalid",
                "error": "Explicitly correct the rejected row",
                "targets": [{"path": "/response/goal_updates/0", "kind": "goal_row"}],
            }
        )

    monkeypatch.setattr(_BatchSession, "turn", guarded_turn)
    monkeypatch.setattr(app.retrieval, "bootstrap", guarded_bootstrap)
    monkeypatch.setattr(runner, "_admit_atomic_native", reject)
    try:
        with pytest.raises(ConversationAllowanceExceeded):
            runner.run(viewer, ids)
        assert rejected == [True] and model.contacts == 1
        with connection_factory() as connection:
            batch_id, recovery = connection.execute(
                "SELECT batch_id,recovery_json FROM workflow_assimilation.shared_identity_sessions"
            ).fetchone()
        assert recovery["state_draft"]["atomic_joint_status"] == "rejected"
        assert recovery["state_draft"]["attempt"] == 1
        spent = model.ledger.budget.snapshot()
    finally:
        model.ledger.close()
    resumed = AskCalls(tmp_path / "ledger", calls=1, resume=True)
    try:
        cold = _cold(connection_factory)
        cold.model._stage_preflight = resumed.stage_preflight
        with pytest.raises(ConversationAllowanceExceeded):
            cold.run(viewer, ids)
        assert resumed.budget.snapshot() == spent
        assert (
            cold.sessions.load(tenant, batch_id)["recovery"]["state_draft"]
            == (recovery["state_draft"])
        )
    finally:
        resumed.close()


def test_rebased_unanswered_resume_refuses_before_preparing_saved_workspace(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    budget = ConversationBudget(calls=1, input_bytes=1_000_000, input_tokens=1000)
    model = OneNativeAuthor()
    model._stage_preflight = lambda stage: budget.require_calls(1, stage)
    contacts = []

    def author(request, rendered, schema):
        ordinal = budget.begin_call(rendered, json.dumps(schema).encode())
        contacts.append(ordinal)
        body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
        workspace = body["workspace"]
        budget.observe(
            {
                "event": "provider_completed",
                "ordinal": ordinal,
                "usage": {"input_tokens": 0},
            }
        )
        return {
            "expected_revision": workspace["revision"],
            "expected_digest": workspace["context_digest"],
            "working_account": "Compare the existing project before updating its State.",
            "open_needs": [],
            "pin_requests": [],
            "actions": [
                {
                    "kind": "identity_lookup",
                    "arguments_json": json.dumps(
                        {
                            "sources": [{"source": "S1", "names": ["Project Lantern"]}],
                        }
                    ),
                }
            ],
        }

    model.rebased_identity_turn = author
    runner = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode="rebased")
    with pytest.raises(ConversationAllowanceExceeded):
        runner.run(viewer, ids)
    assert contacts == [1]
    with connection_factory() as connection:
        batch_id, recovery = connection.execute(
            "SELECT batch_id,recovery_json FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone()
    workspace = recovery["workspace"]
    assert workspace["pending_turn"] is None
    assert workspace["turns"][-1]["response"]["actions"][0]["kind"] == "identity_lookup"

    def forbidden(*args, **kwargs):
        pytest.fail("An unaffordable rebased resume rebuilt context")

    resumed = SharedIdentityBatchRunner(app, model, CONFIG, execution_mode="rebased")
    monkeypatch.setattr(resumed, "_nominate_initial_sources", forbidden)
    monkeypatch.setattr(resumed, "prepare_context", forbidden)
    monkeypatch.setattr(app.retrieval, "bootstrap", forbidden)
    before = budget.snapshot()
    with pytest.raises(ConversationAllowanceExceeded):
        resumed.run(viewer, ids)
    assert budget.snapshot() == before and contacts == [1]
    assert resumed.sessions.load(tenant, batch_id)["recovery"]["workspace"] == workspace
