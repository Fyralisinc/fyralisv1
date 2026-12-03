import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop.object_states import _access_scope_digest
from fyralis.workflows.batch_store import _digest
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.fixture
def stage(connection_factory, instant, tenant):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    model = ScientificModel(search_first=True)
    loop, _, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    return worker, loop, seed.principal, model


def test_fifth_batch_triggers_once_and_restart_keeps_cadence(connection_factory, stage):
    worker, loop, principal, model = stage
    _batches(connection_factory, principal, 1, 4)
    assert worker.run_once(principal)["status"] == "not_due"
    assert not model.discovery_requests
    _batches(connection_factory, principal, 5, 5)
    result = worker.run_once(principal)
    assert result["status"] == "completed", result
    assert result["through_batch_count"] == 5
    assert len(model.discovery_requests) == 1
    assert result["seed_outcomes"][0]["search_count"] == 1
    assert worker.run_once(principal)["status"] == "not_due"
    _batches(connection_factory, principal, 6, 9)
    restarted = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    assert restarted.run_once(principal)["status"] == "not_due"
    _batches(connection_factory, principal, 10, 12)
    result = restarted.run_once(principal)
    assert result["status"] == "completed", result
    assert result["through_batch_count"] == 12  # coalesces backlog; no three redundant calls
    assert result["frontier"]["disposition"] == "no_work"
    assert len(model.discovery_requests) == 1
    with connection_factory() as connection:
        memberships = connection.execute(
            "SELECT cardinality(batch_ids), through_batch_count "
            "FROM semantic_runs.background_learning_jobs ORDER BY through_batch_count"
        ).fetchall()
    assert memberships == [(5, 5), (7, 12)]


def test_claim_restart_reuses_frozen_job(connection_factory, stage):
    worker, loop, principal, model = stage
    _batches(connection_factory, principal, 1, 5)
    job = worker._claim(principal, _access_scope_digest(principal), _digest(principal))
    _batches(connection_factory, principal, 6, 8)
    restarted = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    result = restarted.run_once(principal)
    assert result["status"] == "completed", result
    assert result["job_id"] == job["job_id"]
    assert result["through_batch_count"] == 5
    assert len(model.discovery_requests) == 1
    assert restarted.run_once(principal)["status"] == "not_due"


def test_claim_freezes_only_snapshot_and_keeps_exact_bootstrap_cutoffs(
    connection_factory, stage, instant, monkeypatch
):
    from fyralis.foundation import EvidenceId, RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalSnapshot

    worker, _, principal, model = stage
    worker._retrieval = PostgresRetrieval(connection_factory, clock=FrozenClock(instant))
    _batches(connection_factory, principal, 1, 5)
    with connection_factory() as c:
        latest = c.execute(
            "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
            "AND access_compartments <@ %s::text[] ORDER BY evidence_sequence DESC LIMIT 1",
            (str(principal.tenant_id), sorted(principal.compartments)),
        ).fetchone()[0]
    original = worker._retrieval.bootstrap
    seen = []

    def forbidden(*args, **kwargs):
        seen.append("bootstrap")
        raise AssertionError("A scheduling snapshot must not acquire company context")

    monkeypatch.setattr(worker._retrieval, "bootstrap", forbidden)
    job = worker._claim(principal, _access_scope_digest(principal), _digest(principal))
    assert job is not None
    actual = RetrievalSnapshot.model_validate_json(json.dumps(job["snapshot"]))
    expected = original(
        principal.tenant_id,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(job["job_id"]),
            trigger_evidence_id=EvidenceId(latest),
        ),
    ).snapshot
    assert actual == expected
    assert seen == []
    assert not model.discovery_requests


def test_company_fallback_is_frozen_and_reaches_learning_after_restart(connection_factory, stage):
    worker, loop, principal, model = stage
    registry = ObjectRegistry(connection_factory, EvidenceLedger(connection_factory))
    company = registry.register(
        RegisterObjectRequest(
            tenant_id=principal.tenant_id,
            kind=ObjectKind.ORGANIZATION,
            canonical_name="Example Company",
        ),
        "worker-company-fallback",
    ).object.object_id
    _batches(connection_factory, principal, 1, 5)
    job = worker._claim(principal, _access_scope_digest(principal), _digest(principal), company)
    assert job["fallback_owner_object_id"] == company
    restarted = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    result = restarted.run_once(principal)  # resumes the frozen owner even without a new CLI option
    assert result["status"] == "completed", result
    assert result["fallback_owner_object_id"] == company
    assert any(
        owner.object_id == company for owner in model.hypothesis_requests[0].owner_candidates
    )


def test_busy_worker_does_not_lock_ingestion_and_excludes_duplicate_worker(
    connection_factory,
    stage,
    monkeypatch,
):
    worker, loop, principal, model = stage
    _batches(connection_factory, principal, 1, 5)
    entered, release = Event(), Event()
    original = model.discover_learning

    def slow(request):
        entered.set()
        assert release.wait(10)
        return original(request)

    monkeypatch.setattr(model, "discover_learning", slow)
    second = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker.run_once, principal)
        try:
            assert entered.wait(5)
            assert second.run_once(principal)["status"] == "busy"
            _batches(connection_factory, principal, 6, 10)
            with connection_factory() as c:
                assert c.execute(
                    "SELECT count(*) FROM workflow_assimilation.batches"
                ).fetchone() == (10,)
        finally:
            release.set()
        assert future.result(timeout=10)["status"] == "completed"
    assert len(model.discovery_requests) == 1
    assert second.run_once(principal)["through_batch_count"] == 10


def test_failure_is_durable_and_does_not_retry_every_poll(connection_factory, stage, monkeypatch):
    worker, _, principal, model = stage
    _batches(connection_factory, principal, 1, 5)

    def failed(_):
        raise RuntimeError("deliberate provider failure")

    monkeypatch.setattr(model, "discover_learning", failed)
    result = worker.run_once(principal)
    assert result["status"] == "failed"
    assert result["error"] == "deliberate provider failure"
    assert worker.run_once(principal)["status"] == "not_due"
    _batches(connection_factory, principal, 6, 9)
    assert worker.run_once(principal)["status"] == "not_due"
    with connection_factory() as c:
        assert c.execute(
            "SELECT status FROM semantic_runs.background_learning_jobs"
        ).fetchall() == [("failed",)]


def test_different_principal_does_not_consume_another_principals_batches(connection_factory, stage):
    worker, _, principal, model = stage
    _batches(connection_factory, principal, 1, 5)
    other = principal.model_copy(update={"principal_id": PrincipalId("other-worker")})
    assert worker.run_once(other)["status"] == "not_due"
    assert not model.discovery_requests


def test_real_ingestion_five_batches_then_learning_and_pending_tail(
    connection_factory,
    postgres_database_url,
    tmp_path,
):
    import hashlib

    from fyralis.semantic_loop import LearningDiscoveryOutput, RunCapability
    from fyralis_evaluation.companyyear import (
        CompanyYearCorpusExecutor,
        CorpusExecutionConfig,
        _worker_principal_from_state,
    )
    from tests.support.evaluation_companyyear_learning_lifecycle import _automatic_lifecycle_corpus

    class DismissModel:
        calls = 0

        def discover_learning(self, request):
            self.calls += 1
            return LearningDiscoveryOutput()

        def test_learning_hypothesis(self, request):
            raise AssertionError("No hypothesis was proposed")

        def run_learning_pass_with_tools(self, request, select, prepare):
            select(self.discover_learning(request))

    model = DismissModel()
    corpus, company = _automatic_lifecycle_corpus(tmp_path, revise_sources=False)
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=1),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )
    execution = dict(
        runtime_digest="a" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "state.json",
        execution_id="background-actual-batches",
    )
    # Learning configuration no longer requires an ingestion journal.
    four = executor.execute_runtime(tmp_path, corpus, company, (), max_records=4, **execution)
    worker = executor.application.learning_worker
    assert worker is not None
    principal = _worker_principal_from_state(four)
    assert worker.run_once(principal)["status"] == "not_due"
    assert model.calls == 0
    executor.execute_runtime(tmp_path, corpus, company, (), max_records=1, **execution)
    assert model.calls == 0
    result = worker.run_once(principal)
    with connection_factory() as c:
        batches = c.execute(
            "SELECT batch_id,status,principal_digest FROM workflow_assimilation.batches"
        ).fetchall()
    assert result["status"] == "completed", (result, batches, _digest(principal))
    assert result["through_batch_count"] == 5
    assert model.calls == 1
    final = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    assert final.completed_at is not None
    assert worker.run_once(principal)["status"] == "not_due"
    assert model.calls == 1


def test_lagging_worker_clock_aligns_snapshot_and_replays_after_restart(
    connection_factory, stage, instant
):
    """Rook: discovery sees committed State newer than the worker checkpoint clock."""
    from datetime import datetime, timedelta

    _, loop, principal, model = stage
    old_clock = FrozenClock(instant - timedelta(days=4))
    worker = BackgroundLearningWorker(
        connection_factory,
        loop,
        PostgresRetrieval(connection_factory, clock=old_clock),
        clock=old_clock,
    )
    _batches(connection_factory, principal, 1, 5)
    job = worker._claim(principal, _access_scope_digest(principal), _digest(principal))
    with connection_factory() as c:
        latest = c.execute(
            """SELECT max(effect.created_at)
               FROM semantic_runs.object_local_state_entry_versions entry
               JOIN semantic_runs.object_local_state_effects effect
                 ON effect.tenant_id=entry.tenant_id AND effect.effect_id=entry.formation_effect_id
               WHERE entry.tenant_id=%s AND entry.formation_mode='observed'""",
            (str(principal.tenant_id),),
        ).fetchone()[0]
    assert datetime.fromisoformat(job["snapshot"]["frozen_at"]) >= latest
    # A restart must retain the aligned snapshot even with another lagging clock.
    restarted = BackgroundLearningWorker(
        connection_factory,
        loop,
        PostgresRetrieval(connection_factory, clock=old_clock),
        clock=old_clock,
    )
    result = restarted.run_once(principal)
    assert result["status"] == "completed", result
    assert result["snapshot"] == job["snapshot"]
    assert result["seed_outcomes"][0]["search_count"] == 1
    assert len(model.hypothesis_requests) >= 1
    assert restarted.run_once(principal)["status"] == "not_due"


@pytest.mark.parametrize("unsafe", [False, True])
def test_explicit_recovery_preserves_failure_and_refuses_inflight(
    connection_factory, stage, monkeypatch, unsafe
):
    from fyralis.providers import CodexCliTimeout

    worker, _, principal, model = stage
    _batches(connection_factory, principal, 1, 5)
    original = worker._run_learning_pass

    def fail(*args):
        if not unsafe:
            original(*args)  # All acknowledgements persisted before worker receipt loss.
        else:

            def interrupted(request):
                raise CodexCliTimeout("unacknowledged native conversation")

            monkeypatch.setattr(model, "test_learning_hypothesis", interrupted)
            original(*args)
        raise CodexCliTimeout("lost worker receipt")

    monkeypatch.setattr(worker, "_run_learning_pass", fail)
    failed = worker.run_once(principal)
    assert failed["status"] == "failed"
    job_id = failed["job_id"]
    assert worker.run_once(principal)["status"] == "not_due"
    monkeypatch.setattr(worker, "_run_learning_pass", original)
    if unsafe:
        assert not worker.inspect_job(principal, job_id)["resumable"]
        with pytest.raises(ValueError, match="unfinished"):
            worker.resume_failed(principal, job_id)
        assert worker.inspect_job(principal, job_id)["previous_failures"] == []
        return
    assert worker.inspect_job(principal, job_id)["resumable"]
    calls = len(model.hypothesis_requests)
    resumed = worker.resume_failed(principal, job_id)
    assert resumed["status"] == "completed", resumed
    assert len(model.hypothesis_requests) == calls
    inspection = worker.inspect_job(principal, job_id)
    assert inspection["previous_failures"] == [failed]
    assert not inspection["resumable"]
    other = principal.model_copy(update={"principal_id": PrincipalId("other-operator")})
    with pytest.raises(ValueError, match="not available"):
        worker.inspect_job(other, job_id)
