"""Continuous executor under the actual worker lifecycle; no default adoption."""

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from tests.app.test_background_learning import _batches
from tests.semantic_loop.test_native_learning_pass import PassModel
from tests.semantic_loop.test_scientific_learning import _runtime


class NativePilotWorker(BackgroundLearningWorker):
    def _run_learning_pass(self, frontier_request, seed_request, result):
        self.requests = (frontier_request, seed_request)
        outcome = self._loop.run_pass_with_tools(frontier_request, seed_request)
        result["learning_pass"] = outcome.model_dump(mode="json")
        result["seed_outcomes"] = [o.model_dump(mode="json") for o in outcome.outcomes]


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
