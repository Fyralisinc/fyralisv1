from types import SimpleNamespace

import pytest

from fyralis.app import compose_runtime
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import (
    AutomationSettings,
    RuntimeSettingsService,
    SettingsUpdate,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, TenantId
from fyralis.objects import ObjectRegistry
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import state_access_scope_digest
from fyralis.workflows import workflow_digest
from tests.app.test_background_learning import stage as stage
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_tenth_batch_native_execution_restart_and_changed_settings_hold(connection_factory, stage):
    _, loop, principal, model = stage
    profile = {"limits": "original"}

    def worker(profile=profile):
        return BackgroundLearningWorker(
            connection_factory,
            loop,
            PostgresRetrieval(connection_factory),
            batches_per_learning=10,
            execution_profile=profile,
        )

    _batches(connection_factory, principal, 1, 9)
    assert worker().run_once(principal)["status"] == "not_due"
    assert not model.discovery_requests
    _batches(connection_factory, principal, 10, 10)
    job = worker()._claim(
        principal, state_access_scope_digest(principal), workflow_digest(principal)
    )
    with connection_factory() as c:
        before = c.execute("SELECT * FROM semantic_runs.background_learning_jobs").fetchall()
    changed = worker({"limits": "edited"}).run_once(principal)
    assert changed["status"] == "settings_mismatch" and not model.discovery_requests
    with connection_factory() as c:
        assert (
            c.execute("SELECT * FROM semantic_runs.background_learning_jobs").fetchall() == before
        )
    other = principal.model_copy(update={"principal_id": "other-operator"})
    assert worker().run_once(other)["status"] == "not_due"
    recovered = worker().run_once(principal)
    assert recovered["status"] == "completed", recovered
    assert recovered["job_id"] == job["job_id"]
    assert recovered["execution_profile"] == profile
    assert recovered["through_batch_count"] == 10
    assert len(model.discovery_requests) == 1
    assert worker().run_once(principal)["status"] == "not_due"


def test_finite_polling_requires_grants_stops_on_first_failure_and_never_dispatches_intake(
    tenant, monkeypatch
):
    principal = PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1)
    calls, records = [], []

    def learn(*args, **kwargs):
        calls.append(kwargs)
        return {"status": "failed"}

    runtime = SimpleNamespace(
        learning_worker=SimpleNamespace(run_once=learn), work_installation=None
    )
    config = AutomationSettings(enabled=True, run_work=False)
    with pytest.raises(PermissionError):
        PilotAutomationLoop(runtime, principal, config, authorized=False, record=records.append)
    with pytest.raises(ValueError, match="disabled"):
        PilotAutomationLoop(
            runtime, principal, AutomationSettings(), authorized=True, record=records.append
        )
    loop = PilotAutomationLoop(runtime, principal, config, authorized=True, record=records.append)
    assert calls == records == []
    assert loop.run_once()["status"] == "needs_attention"
    assert loop.run_once()["status"] == "stopped"
    assert len(calls) == len(records) == 1
    assert calls[0] == {"max_passes": 1, "hold_on_failure": True}
    # Advancing the clock past the lifetime prevents another contact without sleeping.
    times = iter([0, 0, 2, 2])
    monkeypatch.setattr("fyralis.app.pilot_worker.time.monotonic", lambda: next(times))
    runtime.learning_worker.run_once = lambda *a, **k: {"status": "not_due"}
    finite = PilotAutomationLoop(
        runtime,
        principal,
        config.model_copy(update={"lifetime_seconds": 1}),
        authorized=True,
        record=records.append,
    )
    finite._run()
    assert finite.last["status"] == "stopped"


def test_work_failure_holds_learning_and_recording_fault_holds_all_dispatch(tenant):
    principal = PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1)
    seen = []
    work = SimpleNamespace(
        run_once=lambda **kwargs: [
            SimpleNamespace(request=SimpleNamespace(command_id="work-1"), status="needs_attention")
        ]
    )

    def make_worker(**kwargs):
        resolve = kwargs["principal"]
        assert resolve(tenant, principal.principal_id) == principal
        assert resolve(tenant, "someone-else") is None
        return work

    runtime = SimpleNamespace(
        work_installation=SimpleNamespace(worker=make_worker),
        learning_worker=SimpleNamespace(run_once=lambda *a, **k: seen.append("learning")),
    )
    loop = PilotAutomationLoop(
        runtime, principal, AutomationSettings(enabled=True), authorized=True, record=seen.append
    )
    assert loop.run_once()["status"] == "needs_attention"
    assert len(seen) == 1 and "learning" not in seen
    work.run_once = lambda **kwargs: []

    def broken(_):
        raise OSError("status storage failed")

    fault = PilotAutomationLoop(
        runtime,
        principal,
        AutomationSettings(enabled=True, run_learning=False),
        authorized=True,
        record=broken,
    )
    with pytest.raises(OSError):
        fault.run_once()
    assert fault.stopping.is_set() and fault.last["status"] == "failed"
    assert fault.run_once()["status"] == "stopped"


def test_failed_automatic_job_stays_held_after_restart_and_explicit_recovery_completes(
    connection_factory, stage, monkeypatch
):
    worker, loop, principal, model = stage
    worker.execution_profile = {"limits": "original"}
    _batches(connection_factory, principal, 1, 5)
    original = worker._run_learning_pass

    def lost_receipt(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("worker receipt lost after native acknowledgement")

    monkeypatch.setattr(worker, "_run_learning_pass", lost_receipt)
    failed = worker.run_once(principal, hold_on_failure=True)
    assert failed["status"] == "failed"
    calls = len(model.hypothesis_requests)
    _batches(connection_factory, principal, 6, 10)
    changed = BackgroundLearningWorker(
        connection_factory,
        loop,
        PostgresRetrieval(connection_factory),
        execution_profile={"limits": "edited"},
    )
    assert not changed.inspect_job(principal, failed["job_id"])["resumable"]
    with pytest.raises(ValueError, match="original execution settings"):
        changed.resume_failed(principal, failed["job_id"])
    restarted = BackgroundLearningWorker(
        connection_factory,
        loop,
        PostgresRetrieval(connection_factory),
        execution_profile=worker.execution_profile,
    )
    held = restarted.run_once(principal, hold_on_failure=True)
    assert held["status"] == "failed" and held["job_id"] == failed["job_id"]
    assert len(model.hypothesis_requests) == calls
    recovered = restarted.resume_failed(principal, failed["job_id"])
    assert recovered["status"] == "completed", recovered
    assert len(model.hypothesis_requests) == calls
    assert restarted.inspect_job(principal, failed["job_id"])["previous_failures"] == [failed]


@pytest.mark.parametrize("cadence", [1, 3, 12])
def test_custom_saved_cadence_executes_each_prefix_once(
    connection_factory,
    stage,
    tmp_path,
    instant,
    cadence,
):
    _, _, principal, model = stage
    path = tmp_path / "custom-cadence.json"
    manager = RuntimeSettingsService(path, principal.tenant_id, lambda p: p == principal)
    manager.update(
        principal,
        SettingsUpdate(
            expected_revision=0,
            changes={"automation.learning_every_batches": cadence},
        ),
    )
    assert manager.active.settings.automation.learning_every_batches == 10
    assert not model.discovery_requests

    def restart():
        settings = RuntimeSettingsService(path, principal.tenant_id, lambda p: p == principal)
        application = compose_runtime(
            connection_factory,
            ScriptedProvider(()),
            scientific_learning_model=model,
            runtime_settings=settings,
            clock=FrozenClock(instant),
        )
        assert application.learning_worker is not None
        assert application.learning_worker.batches_per_learning == cadence
        assert application.learning_worker.execution_profile is not None
        return application.learning_worker

    worker = restart()
    _batches(connection_factory, principal, 1, cadence - 1)
    assert worker.run_once(principal)["status"] == "not_due"
    assert not model.discovery_requests
    _batches(connection_factory, principal, cadence, cadence)
    first = worker.run_once(principal)
    assert first["status"] == "completed", first
    assert first["through_batch_count"] == cadence
    assert len(model.discovery_requests) == 1
    calls = len(model.hypothesis_requests)

    restarted = restart()
    assert restarted.run_once(principal)["status"] == "not_due"
    assert len(model.hypothesis_requests) == calls
    _batches(connection_factory, principal, cadence + 1, 2 * cadence - 1)
    assert restarted.run_once(principal)["status"] == "not_due"
    _batches(connection_factory, principal, 2 * cadence, 2 * cadence)
    second = restarted.run_once(principal)
    assert second["status"] == "completed", second
    assert second["job_id"] != first["job_id"]
    assert second["through_batch_count"] == 2 * cadence
    # Scheduling is due even when the second prefix adds no new observed State.
    # Do not force another hypothesis just to turn a valid no-work pass into activity.
    calls = len(model.hypothesis_requests)
    assert restart().run_once(principal)["status"] == "not_due"
    assert len(model.hypothesis_requests) == calls
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT through_batch_count,cardinality(batch_ids),status "
            "FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s "
            "ORDER BY through_batch_count",
            (str(principal.tenant_id),),
        ).fetchall() == [(cadence, cadence, "completed"), (2 * cadence, cadence, "completed")]


def test_automatic_prefixes_are_isolated_across_tenants(connection_factory, stage, instant):
    _, loop_a, principal_a, model_a = stage
    tenant_b = TenantId(str(principal_a.tenant_id) + "-second")
    ledger_b = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry_b = ObjectRegistry(connection_factory, ledger_b, clock=FrozenClock(instant))
    model_b = ScientificModel(search_first=True)
    loop_b, _, seed_b = _runtime(
        connection_factory,
        instant,
        ledger_b,
        registry_b,
        tenant_b,
        model_b,
    )
    principal_b = seed_b.principal
    assert principal_a.principal_id == principal_b.principal_id
    assert principal_a.tenant_id != principal_b.tenant_id

    def worker(loop):
        return BackgroundLearningWorker(
            connection_factory,
            loop,
            PostgresRetrieval(connection_factory),
            batches_per_learning=3,
        )

    _batches(connection_factory, principal_a, 1, 3)
    assert worker(loop_b).run_once(principal_b)["status"] == "not_due"
    assert not model_a.discovery_requests and not model_b.discovery_requests
    first = worker(loop_a).run_once(principal_a)
    assert first["status"] == "completed" and first["through_batch_count"] == 3, first
    with pytest.raises(ValueError, match="not available to this principal"):
        worker(loop_b).inspect_job(principal_b, first["job_id"])

    _batches(connection_factory, principal_b, 1, 2)
    assert worker(loop_b).run_once(principal_b)["status"] == "not_due"
    assert not model_b.discovery_requests
    _batches(connection_factory, principal_b, 3, 3)
    second = worker(loop_b).run_once(principal_b)
    assert second["status"] == "completed" and second["through_batch_count"] == 3, second
    assert first["job_id"] != second["job_id"]
    with pytest.raises(ValueError, match="not available to this principal"):
        worker(loop_a).inspect_job(principal_a, second["job_id"])
    assert len(model_a.discovery_requests) == len(model_b.discovery_requests) == 1
    with connection_factory() as connection:
        object_ids = {
            principal.tenant_id: {
                row[0]
                for row in connection.execute(
                    "SELECT object_id FROM objects.objects WHERE tenant_id=%s",
                    (str(principal.tenant_id),),
                )
            }
            for principal in (principal_a, principal_b)
        }
        assert connection.execute(
            "SELECT tenant_id,through_batch_count,status "
            "FROM semantic_runs.background_learning_jobs ORDER BY tenant_id",
        ).fetchall() == sorted(
            [
                (str(principal_a.tenant_id), 3, "completed"),
                (str(principal_b.tenant_id), 3, "completed"),
            ]
        )
    assert not object_ids[principal_a.tenant_id] & object_ids[principal_b.tenant_id]
    for principal, model in ((principal_a, model_a), (principal_b, model_b)):
        assert {
            str(entry.object_id)
            for request in model.discovery_requests
            for entry in request.frontier_entries
        } <= object_ids[principal.tenant_id]
    calls = (len(model_a.hypothesis_requests), len(model_b.hypothesis_requests))
    assert worker(loop_a).run_once(principal_a)["status"] == "not_due"
    assert worker(loop_b).run_once(principal_b)["status"] == "not_due"
    assert (len(model_a.hypothesis_requests), len(model_b.hypothesis_requests)) == calls


@pytest.mark.parametrize(
    "status,continues",
    [
        ("completed", True),
        ("not_due", True),
        ("busy", True),
        ("running", True),
        ("publication_pending", True),
        ("failed", False),
        ("budget_paused", False),
        ("settings_mismatch", False),
        ("unknown_usage", False),
    ],
)
def test_automatic_outcome_matrix_prevents_unapproved_redispatch(tenant, status, continues):
    principal = PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1)
    original = {
        "status": status,
        "job_id": "retained-job",
        "pending_publication_seed_ids": ["acknowledged-seed"],
        "acknowledged_answer": "Exact research remains pending registration.",
    }
    calls, records = [], []

    def poll(actual, **options):
        assert actual == principal
        calls.append(options)
        return original if len(calls) == 1 else {"status": "not_due"}

    loop = PilotAutomationLoop(
        SimpleNamespace(learning_worker=SimpleNamespace(run_once=poll), work_installation=None),
        principal,
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=records.append,
    )
    first = loop.run_once()
    assert first["learning"] == original
    assert first["status"] == ("running" if continues else "needs_attention")
    assert loop.stopping.is_set() is not continues
    second = loop.run_once()
    assert second["status"] == ("running" if continues else "stopped")
    assert len(calls) == len(records) == (2 if continues else 1)
    assert all(options == {"max_passes": 1, "hold_on_failure": True} for options in calls)
    assert records[0]["learning"] == original
    if continues:
        assert records[1]["learning"] == {"status": "not_due"}
    # Durable pending publication is allowed to keep polling; it is neither failed
    # inference nor permission to modify/research the already acknowledged answer.
    assert original["pending_publication_seed_ids"] == ["acknowledged-seed"]
    assert original["acknowledged_answer"] == "Exact research remains pending registration."


@pytest.mark.parametrize(
    "reason,continues",
    [
        ("question_yield", True),
        ("time_budget", True),
        ("tool_budget", False),
        ("host_repair", False),
        (None, False),
    ],
)
def test_only_ordinary_learning_checkpoints_keep_the_existing_poller_running(
    tenant, reason, continues
):
    principal = PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1)
    worker = SimpleNamespace(
        run_once=lambda *a, **k: {
            "status": "budget_paused",
            "checkpoint_reason": reason,
        }
    )
    loop = PilotAutomationLoop(
        SimpleNamespace(learning_worker=worker, work_installation=None),
        principal,
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=lambda _: None,
    )
    assert loop.run_once()["status"] == ("running" if continues else "needs_attention")
    assert loop.stopping.is_set() is not continues


def test_automatic_status_storage_failure_holds_next_dispatch(tenant):
    principal = PrincipalContext(tenant_id=tenant, principal_id="pilot", policy_version=1)
    calls = []

    def poll(*args, **options):
        calls.append(options)
        return {"status": "publication_pending", "job_id": "retained-job"}

    def failed_record(_):
        raise OSError("status receipt failed")

    loop = PilotAutomationLoop(
        SimpleNamespace(learning_worker=SimpleNamespace(run_once=poll), work_installation=None),
        principal,
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=failed_record,
    )
    with pytest.raises(OSError, match="status receipt failed"):
        loop.run_once()
    assert loop.stopping.is_set() and loop.last == {
        "status": "failed",
        "error": "status_record_failed",
    }
    assert loop.run_once()["status"] == "stopped"
    assert calls == [{"max_passes": 1, "hold_on_failure": True}]
