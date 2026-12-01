"""The actual pilot distinguishes acknowledged quota waits from failure and pause."""

from types import SimpleNamespace

import pytest

from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings
from fyralis.semantic_loop.scientific_learning import LearningBudgetPaused
from tests.app.test_learning_pending_progress_contract import _acknowledged_answer
from tests.app.test_learning_pending_progress_contract import pending_stage as pending_stage
from tests.app.test_learning_pending_recovery_contract import _fresh
from tests.semantic_loop.test_background_learning_concurrency import _objects
from tests.support.app_background_learning import _batches
from tests.support.observed_states import _append_connected_observed_states
from tests.support.semantic_loop_scientific_learning import ScientificModel


def test_actual_pilot_preserves_pending_publication_and_learns_new_batches(
    connection_factory, pending_stage, instant
):
    worker, loop, principal, model = pending_stage()
    records = []
    pilot = PilotAutomationLoop(
        SimpleNamespace(learning_worker=worker, work_installation=None),
        principal,
        AutomationSettings(enabled=True, run_work=False, learning_max_passes_per_cycle=2),
        authorized=True,
        record=records.append,
    )
    first = pilot.run_once()
    assert first["learning"]["status"] == "publication_pending", first
    assert not pilot.stopping.is_set()
    pending_seed = model.selected_ids[0][0]
    acknowledged = _acknowledged_answer(connection_factory, pending_seed)
    assert pilot.run_once()["learning"]["status"] == "not_due"
    assert model.sessions == 2

    workflow, projects = _objects(
        connection_factory, model.registry, principal.tenant_id, principal
    )
    _append_connected_observed_states(
        connection_factory,
        instant,
        model.ledger,
        model.registry,
        principal.tenant_id,
        principal,
        workflow,
        projects[:3],
        loop._object_states,
    )
    _batches(connection_factory, principal, 6, 10)
    later_model = ScientificModel()
    later_worker, _ = _fresh(connection_factory, loop, later_model)
    pilot.runtime.learning_worker = later_worker
    later = pilot.run_once()
    assert later["learning"]["status"] == "completed", later
    assert later["learning"]["job_id"] != first["learning"]["job_id"]
    assert later["learning"]["through_batch_count"] == 10
    assert len(later_model.discovery_requests) == len(later_model.hypothesis_requests) == 1
    assert not pilot.stopping.is_set()
    assert _acknowledged_answer(connection_factory, pending_seed) == acknowledged
    assert acknowledged == model.pending_ack
    assert loop._config.max_open_investigations_per_tenant == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.background_learning_jobs WHERE job_id=%s",
            (first["learning"]["job_id"],),
        ).fetchone() == ("publication_pending",)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)
    assert pilot.run_once()["learning"]["status"] == "not_due"
    assert len(later_model.hypothesis_requests) == 1
    model.free_slot()  # an explicit supported closure in this fixture, never a quota increase
    calls = len(later_model.hypothesis_requests)
    recovered = later_worker.resume_failed(principal, first["learning"]["job_id"])
    assert recovered["status"] == "completed", recovered
    assert _acknowledged_answer(connection_factory, pending_seed) == acknowledged
    assert len(later_model.hypothesis_requests) == calls
    assert not pilot.stopping.is_set()


@pytest.mark.parametrize("status", ["failed", "budget_paused"])
def test_pilot_still_stops_at_real_failure_or_budget_pause(tenant, status):
    from fyralis.foundation import PrincipalContext

    calls = []

    def poll(*args, **options):
        calls.append(options)
        return {"status": status}

    pilot = PilotAutomationLoop(
        SimpleNamespace(learning_worker=SimpleNamespace(run_once=poll), work_installation=None),
        PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1),
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=lambda _: None,
    )
    assert pilot.run_once()["status"] == "needs_attention"
    assert pilot.run_once()["status"] == "stopped"
    assert calls == [{"max_passes": 1, "hold_on_failure": True}]


@pytest.mark.parametrize("physical_failure", [False, True])
def test_durable_budget_control_is_distinct_from_a_physical_failure_after_checkpoint(
    pending_stage, monkeypatch, physical_failure
):
    worker, _, principal, model = pending_stage(pause=True)
    execute = model.run_learning_pass_with_tools

    def run(*args, **options):
        try:
            return execute(*args, **options)
        except LearningBudgetPaused:
            if physical_failure:
                raise RuntimeError("transport failed after checkpoint") from None
            raise

    monkeypatch.setattr(model, "run_learning_pass_with_tools", run)
    result = worker.run_once(principal, max_passes=2, hold_on_failure=True)
    assert result["status"] == ("failed" if physical_failure else "budget_paused"), result
    assert result["learning_pass"]["status"] == "budget_paused"
    assert result["learning_pass"]["paused_seed_ids"]
    assert result["learning_pass"]["pending_publication_seed_ids"]
    assert model.sessions == 1
    assert worker.run_once(principal, hold_on_failure=True)["status"] == result["status"]
    assert model.sessions == 1
