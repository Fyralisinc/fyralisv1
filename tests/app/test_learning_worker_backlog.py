"""Frozen backlog continuation across real PostgreSQL Learning receipts."""

from unittest.mock import patch

import pytest

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput
from tests.app.test_background_learning import _batches
from tests.app.test_native_learning_worker_pilot import NativePilotWorker
from tests.semantic_loop.test_native_learning_pass import PassModel
from tests.semantic_loop.test_scientific_learning import _runtime


class EmptyModel(PassModel):
    def __init__(self):
        super().__init__(empty=True)
        self.calls = 0

    def discover_learning(self, request):
        self.calls += 1
        return LearningDiscoveryOutput()


@pytest.fixture
def stage(connection_factory, instant, tenant):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    model = EmptyModel()
    loop, _, request = _runtime(connection_factory, instant, ledger, registry, tenant, model)
    return loop, request, model


def worker_class(native):
    base = NativePilotWorker if native else BackgroundLearningWorker

    class SmallPassWorker(base):
        def _run_learning_pass(self, frontier, seed, result):
            self.visited = [*getattr(self, "visited", []), frontier.learning_run_id]
            super()._run_learning_pass(
                frontier.model_copy(update={"max_meaningful_transitions": 3}), seed, result
            )

    return SmallPassWorker


@pytest.mark.parametrize("native", [False, True])
def test_drains_all_frozen_state_and_replays_every_pass(connection_factory, stage, native):
    loop, request, model = stage
    cls = worker_class(native)
    worker = cls(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    result = worker.run_once(request.principal)
    assert result["status"] == "completed", result
    assert len(result["passes"]) > 1
    assert result["processed_through_sequence"] == result["observed_through_sequence"]
    assert all(
        p["through_learning_sequence"] > p["from_learning_sequence"] for p in result["passes"]
    )
    assert len(set(worker.visited)) == len(result["passes"])
    counts = (model.calls, model.sessions)
    assert worker.run_once(request.principal)["status"] == "not_due"
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.background_learning_jobs SET status='running',result=NULL,"
            "completed_at=NULL WHERE job_id=%s",
            (result["job_id"],),
        )
    recovered = cls(connection_factory, loop, PostgresRetrieval(connection_factory)).run_once(
        request.principal
    )
    assert recovered["status"] == "completed"
    assert (model.calls, model.sessions) == counts
    assert len(recovered["passes"]) == len(result["passes"])


@pytest.mark.parametrize("native", [False, True])
def test_legacy_premature_completion_is_recovered_without_new_batches(
    connection_factory, stage, native
):
    loop, request, _model = stage
    worker = worker_class(native)(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    # Reproduce the old bug: mark complete after one real bounded pass.
    with patch.object(worker, "_has_pending_state", return_value=False):
        original = worker.run_once(request.principal)
    assert original["processed_through_sequence"] < original["observed_through_sequence"]
    result = worker.run_once(request.principal)
    assert result["status"] == "completed"
    assert result["previous_completion"] == original
    assert result["processed_through_sequence"] == original["observed_through_sequence"]
    assert worker.run_once(request.principal)["status"] == "not_due"


@pytest.mark.parametrize("native", [False, True])
def test_crash_after_later_pass_checkpoint_does_not_skip_that_pass(
    connection_factory, stage, native
):
    loop, request, model = stage
    cls = worker_class(native)
    worker = cls(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    real = worker._run_learning_pass
    visited = []

    class Crash(BaseException):
        pass

    def crash(frontier, seed, result):
        visited.append(frontier.learning_run_id)
        real(frontier, seed, result)
        if len(visited) == 2:
            raise Crash()

    with patch.object(worker, "_run_learning_pass", side_effect=crash), pytest.raises(Crash):
        worker.run_once(request.principal)
    counts = (model.calls, model.sessions)
    restarted = cls(connection_factory, loop, PostgresRetrieval(connection_factory))
    result = restarted.run_once(request.principal)
    assert result["status"] == "completed"
    assert restarted.visited[:2] == visited
    assert model.calls + model.sessions - sum(counts) == len(result["passes"]) - 2


def test_no_progress_fails_instead_of_spinning_or_claiming_success(connection_factory, stage):
    loop, request, model = stage
    worker = worker_class(False)(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    real = worker._run_learning_pass

    def stalled(frontier, seed, result):
        real(frontier, seed, result)
        with connection_factory() as c:
            c.execute(
                "UPDATE semantic_runs.learning_batches SET through_learning_sequence="
                "from_learning_sequence WHERE learning_run_id=%s",
                (str(frontier.learning_run_id),),
            )

    with patch.object(worker, "_run_learning_pass", side_effect=stalled):
        result = worker.run_once(request.principal)
    assert result["status"] == "failed"
    assert "no progress" in result["error"]
    assert model.calls == 1


@pytest.mark.parametrize("native", [False, True])
def test_new_correction_during_drain_waits_for_next_frozen_job(
    connection_factory,
    stage,
    native,
    instant,
):
    from fyralis.foundation import ObjectId
    from tests.semantic_loop.test_learning_runtime import _append_connected_observed_states

    loop, request, _model = stage
    worker = worker_class(native)(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    real = worker._run_learning_pass
    added = False
    cutoff = None

    def append_after_first(frontier, seed, result):
        nonlocal added, cutoff
        real(frontier, seed, result)
        if added:
            return
        added = True
        cutoff = frontier.observed_through_sequence
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
        registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
        with connection_factory() as c:
            rows = c.execute("SELECT canonical_name,object_id FROM objects.objects").fetchall()
        objects = {
            name: registry.get(request.tenant_id, ObjectId(oid), request.principal)
            for name, oid in rows
        }
        _append_connected_observed_states(
            connection_factory,
            instant,
            ledger,
            registry,
            request.tenant_id,
            request.principal,
            objects["Release Readiness Workflow"],
            tuple(objects[name] for name in ("Atlas", "Beacon", "Comet")),
            loop._object_states,
        )
        _batches(connection_factory, request.principal, 6, 10)

    with patch.object(worker, "_run_learning_pass", side_effect=append_after_first):
        first = worker.run_once(request.principal)
    assert first["status"] == "completed", first
    assert first["through_batch_count"] == 5
    assert first["processed_through_sequence"] == cutoff
    assert first["observed_through_sequence"] == cutoff
    second = worker.run_once(request.principal)
    assert second["status"] == "completed", second
    assert second["through_batch_count"] == 10
    assert second["observed_through_sequence"] > cutoff
    assert second["passes"][0]["from_learning_sequence"] == cutoff
    assert second["processed_through_sequence"] == second["observed_through_sequence"]
    assert worker.run_once(request.principal)["status"] == "not_due"


@pytest.mark.parametrize("native", [False, True])
def test_legacy_recovery_crash_after_final_checkpoint_still_finishes_job(
    connection_factory,
    stage,
    native,
):
    loop, request, model = stage
    cls = worker_class(native)
    worker = cls(connection_factory, loop, PostgresRetrieval(connection_factory))
    _batches(connection_factory, request.principal, 1, 5)
    with patch.object(worker, "_has_pending_state", return_value=False):
        original = worker.run_once(request.principal)
    real = worker._run_learning_pass

    class Crash(BaseException):
        pass

    def crash_at_last(frontier, seed, result):
        real(frontier, seed, result)
        with connection_factory() as c:
            through = c.execute(
                "SELECT through_learning_sequence FROM semantic_runs.learning_batches "
                "WHERE learning_run_id=%s",
                (str(frontier.learning_run_id),),
            ).fetchone()[0]
        if through == original["observed_through_sequence"]:
            raise Crash()

    with (
        patch.object(worker, "_run_learning_pass", side_effect=crash_at_last),
        pytest.raises(Crash),
    ):
        worker.run_once(request.principal)
    counts = (model.calls, model.sessions)
    result = cls(connection_factory, loop, PostgresRetrieval(connection_factory)).run_once(
        request.principal
    )
    assert result["status"] == "completed"
    assert result["previous_completion"] == original
    assert result["processed_through_sequence"] == original["observed_through_sequence"]
    assert (model.calls, model.sessions) == counts
