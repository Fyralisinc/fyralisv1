"""Continuous executor under the actual default worker lifecycle."""

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from tests.support.app_background_learning import _batches
from tests.support.app_native_learning_worker_pilot import NativePilotWorker
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


def test_native_worker_due_publication_restart_and_lost_worker_ack(
    connection_factory,
    instant,
    tenant,
):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    model = PassModel()
    loop, _, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    worker = NativePilotWorker(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 4)
    assert worker.run_once(request.principal)["status"] == "not_due"
    _batches(connection_factory, request.principal, 5, 5)
    result = worker.run_once(
        request.principal, fallback_owner_object_id=request.fallback_owner_object_id
    )
    assert result["status"] == "completed", result
    assert model.sessions == 1
    assert result["seed_outcomes"][0]["disposition"] == "learned_belief"
    assert result["through_batch_count"] == 5
    assert result["observed_through_sequence"] > 0
    assert all(
        r.observed_through_sequence == result["observed_through_sequence"] for r in worker.requests
    )
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.background_learning_jobs "
            "SET status='running',result=NULL,completed_at=NULL WHERE job_id=%s",
            (result["job_id"],),
        )
    again = NativePilotWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    ).run_once(request.principal)
    assert again["status"] == "completed"
    assert again["learning_pass"]["replayed"]
    assert model.sessions == 1
    assert again["fallback_owner_object_id"] == result["fallback_owner_object_id"]
    assert worker.run_once(request.principal)["status"] == "not_due"


def test_default_worker_preserves_accepted_sibling_after_native_interruption(
    connection_factory,
    instant,
    tenant,
):
    from fyralis.app.learning_worker import BackgroundLearningWorker

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    model = PassModel(stop="before_second")
    loop, _, request = _runtime(
        connection_factory,
        instant,
        ledger,
        registry,
        tenant,
        model,
        fallback_owner=True,
    )
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    _batches(connection_factory, request.principal, 1, 5)
    result = worker.run_once(
        request.principal, fallback_owner_object_id=request.fallback_owner_object_id
    )
    assert result["status"] == "failed"
    assert [item["disposition"] for item in result["seed_outcomes"]] == ["learned_belief"]
    assert not worker.inspect_job(request.principal, result["job_id"])["resumable"]
    assert worker.run_once(request.principal)["status"] == "not_due"
    assert model.sessions == 1


def test_worker_recovers_acknowledged_publication_without_restarting_model(
    connection_factory,
    instant,
    tenant,
    monkeypatch,
):
    from fyralis.app.learning_worker import BackgroundLearningWorker

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    model = PassModel()
    model.seed_count = 1
    loop, _, request = _runtime(
        connection_factory,
        instant,
        ledger,
        registry,
        tenant,
        model,
        fallback_owner=True,
    )
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    _batches(connection_factory, request.principal, 1, 5)
    original = loop.submit_question

    def fail(*args, **kwargs):
        raise ValueError("publication adapter rejected acknowledged output")

    monkeypatch.setattr(loop, "submit_question", fail)
    failed = worker.run_once(
        request.principal, fallback_owner_object_id=request.fallback_owner_object_id
    )
    assert failed["status"] == "failed"
    assert worker.inspect_job(request.principal, failed["job_id"])["resumable"]
    monkeypatch.setattr(loop, "submit_question", original)
    recovered = worker.resume_failed(request.principal, failed["job_id"])
    assert recovered["status"] == "completed", recovered
    assert recovered["seed_outcomes"][0]["disposition"] == "learned_belief"
    assert model.sessions == 1
