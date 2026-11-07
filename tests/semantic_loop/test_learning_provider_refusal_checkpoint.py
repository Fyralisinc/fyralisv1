"""An operator-verified refusal is not a timeout and never erases accepted research."""

import json
from unittest.mock import patch

import pytest

from fyralis.semantic_loop.errors import SemanticRunConflict
from tests.semantic_loop.test_native_learning_pass import pass_runtime as pass_runtime


def test_verified_provider_refusal_continues_exact_pending_question_and_replays(
    pass_runtime, connection_factory
):
    loop, frontier, request, model = pass_runtime(stop="before_second")
    with pytest.raises(RuntimeError, match="interrupted second question"):
        loop.run_pass_with_tools(frontier, request)
    assert loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    ) == ("unfinished native provider or publication boundary",)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE tenant_id=%s AND learning_run_id=%s ORDER BY seed_ordinal",
            (str(request.tenant_id), str(frontier.learning_run_id)),
        ).fetchall()
        first = rows[0]
        pending = rows[1][0]
        issued = c.execute(
            "SELECT issued_digest FROM semantic_runs.learning_conversations WHERE seed_id=%s",
            (pending,),
        ).fetchone()[0]
    checkpoint = loop._checkpoint_native_budget(
        frontier,
        tuple(row[0] for row in rows),
        {
            "tool": "verified_provider_refusal",
            "arguments": {
                "failure_code": "model_capacity",
                "provider_failure_receipt_sha256": "a" * 64,
                "held_usage_preserved": True,
            },
        },
    )
    assert checkpoint["checkpoint"]["reason"] == "provider_refusal"
    assert checkpoint["checkpoint"]["paused_seed_ids"] == [pending]
    assert checkpoint["checkpoint"]["issued_context_digests"] == {pending: issued}
    with patch.object(model, "run_learning_pass_with_tools", None):
        saved = loop._finish_native_pass(frontier, request, replayed=True)
    assert saved.status == "budget_paused" and len(saved.outcomes) == 1
    assert not loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )
    continued = []

    def resume(discovery, select, prepare, *, resume_seed_ids=None, **kwargs):
        assert resume_seed_ids == (pending,)
        question = prepare(pending)
        assert question.current().seed_id == pending
        continued.append(pending)
        model.write = False
        output = model.test_learning_hypothesis(question.current())
        question.explain(output.reason)
        question.submit(output)

    with patch.object(model, "run_learning_pass_with_tools", side_effect=resume):
        result = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert result.status == "completed" and len(result.outcomes) == 2
    assert continued == [pending]
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (first[0],),
            ).fetchone()
            == first
        )
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("no provider")
    ):
        replay = loop.run_pass_with_tools(frontier, request)
    assert replay.replayed
    assert (
        json.loads(replay.model_dump_json())["outcomes"]
        == json.loads(result.model_dump_json())["outcomes"]
    )
    with pytest.raises(SemanticRunConflict, match="not available"):
        loop._checkpoint_native_budget(frontier, (pending,), {"tool": "verified_provider_refusal"})


def test_worker_refusal_requires_explicit_paused_recovery_without_repeating_sibling(
    connection_factory, instant, tenant
):
    from fyralis.app.learning_worker import BackgroundLearningWorker
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock
    from fyralis.objects import ObjectRegistry
    from fyralis.retrieval import PostgresRetrieval
    from tests.support.app_background_learning import _batches
    from tests.support.semantic_loop_native_learning_pass import PassModel
    from tests.support.semantic_loop_scientific_learning import _runtime

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    model = PassModel(stop="before_second")
    loop, _, request = _runtime(
        connection_factory, instant, ledger, registry, tenant, model, fallback_owner=True
    )
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    _batches(connection_factory, request.principal, 1, 5)
    captured = []
    original_run = worker._run_learning_pass

    def capture(frontier, seed, result, **kwargs):
        captured.append((frontier, seed))
        return original_run(frontier, seed, result, **kwargs)

    with patch.object(worker, "_run_learning_pass", side_effect=capture):
        failed = worker.run_once(
            request.principal,
            fallback_owner_object_id=request.fallback_owner_object_id,
            max_passes=1,
            hold_on_failure=True,
        )
    assert failed["status"] == "failed" and model.sessions == 1
    assert not worker.inspect_job(request.principal, failed["job_id"])["resumable"]
    frontier, seed_request = captured[0]
    with connection_factory() as c:
        rows = c.execute(
            "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE tenant_id=%s AND learning_run_id=%s ORDER BY seed_ordinal",
            (str(request.tenant_id), str(frontier.learning_run_id)),
        ).fetchall()
    first, pending = rows[0], rows[1][0]
    loop._checkpoint_native_budget(
        frontier, tuple(row[0] for row in rows), {"tool": "verified_provider_refusal"}
    )
    loop._finish_native_pass(frontier, seed_request, replayed=True)
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("no automatic retry")
    ):
        paused = worker.resume_failed(request.principal, failed["job_id"], max_passes=1)
        assert paused["status"] == "budget_paused"
        assert paused["checkpoint_reason"] == "provider_refusal"
        blocked = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
        assert blocked["status"] == "budget_paused" and "passes" not in blocked
        assert "Explicit native recovery" in blocked["message"]
    continued = []

    def resume(discovery, select, prepare, *, resume_seed_ids=None, **kwargs):
        assert resume_seed_ids == (pending,)
        question = prepare(pending)
        continued.append(pending)
        model.write = False
        output = model.test_learning_hypothesis(question.current())
        question.explain(output.reason)
        question.submit(output)

    with patch.object(model, "run_learning_pass_with_tools", side_effect=resume):
        completed = worker.resume_failed(request.principal, failed["job_id"], max_passes=1)
    assert completed["status"] == "completed", completed.get("error")
    assert continued == [pending]
    inspection = worker.inspect_job(request.principal, failed["job_id"])
    assert inspection["previous_failures"] == [failed, paused]
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (first[0],),
            ).fetchone()
            == first
        )
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("no replay provider")
    ):
        replay = loop.run_pass_with_tools(frontier, seed_request)
    assert replay.replayed and replay.status == "completed"
