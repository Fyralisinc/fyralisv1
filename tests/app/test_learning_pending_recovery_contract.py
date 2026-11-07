"""Pending registration preserves exact input and explicit recovery across later work."""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from psycopg.rows import dict_row

from fyralis.app.learning_worker import LEARNING_SCOPE, BackgroundLearningWorker
from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import (
    LearningBudgetPaused,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.app.test_learning_pending_progress_contract import (
    _acknowledged_answer,
)
from tests.app.test_learning_pending_progress_contract import (
    pending_stage as _pending_stage,
)
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_scientific_learning import ScientificModel

pending_stage = _pending_stage  # reuse the same owned fixture without another database


@pytest.mark.parametrize("status", ["publication_pending", "budget_paused", "failed"])
def test_cli_watch_continues_only_acknowledged_publication_waiters(monkeypatch, tmp_path, status):
    from scripts import run_current

    polls, sleeps = [], []

    def poll(principal, **options):
        polls.append(options)
        return {"status": status if len(polls) == 1 else "failed"}

    app = SimpleNamespace(
        normal_write_capabilities=frozenset(),
        workflow_lease_duration=timedelta(seconds=30),
        learning_worker=SimpleNamespace(run_once=poll),
        goal_reasoning=None,
        config=run_current.SemanticExecutionConfig(),
    )
    monkeypatch.setattr(run_current, "compose_runtime", lambda *args, **kwargs: app)
    monkeypatch.setattr(
        run_current,
        "CodexCliProvider",
        lambda config, **kwargs: SimpleNamespace(
            config=config, supports_identity_selectors=False, supports_atomic_joint_submission=False
        ),
    )
    monkeypatch.setattr(run_current.time, "sleep", sleeps.append)
    monkeypatch.setattr(
        run_current, "_run_process", lambda *a, **k: pytest.fail("Provider forbidden")
    )
    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql://unused-provider-free")
    result = run_current.main(
        [
            "learn",
            "--watch",
            "--authorize-live",
            "--tenant",
            "fixture",
            "--principal",
            "fixture",
            "--receipts",
            str(tmp_path / "receipts"),
        ]
    )
    assert result == 1  # the injected explicit failure terminates every variant
    assert len(polls) == (2 if status == "publication_pending" else 1)
    assert sleeps == ([5] if status == "publication_pending" else [])


def _requests(principal, result, run_id):
    frontier = ScientificLearningFrontierRequest(
        tenant_id=principal.tenant_id,
        learning_run_id=RunId(run_id),
        principal=principal,
        learning_scope=LEARNING_SCOPE,
        observed_through_sequence=result["observed_through_sequence"],
        max_meaningful_transitions=6,
    )
    seed = ScientificLearningSeedRequest.model_validate_json(
        json.dumps(
            {
                "tenant_id": str(principal.tenant_id),
                "principal": principal.model_dump(mode="json"),
                "learning_scope": LEARNING_SCOPE,
                "snapshot": result["snapshot"],
                "observed_through_sequence": result["observed_through_sequence"],
            }
        )
    )
    return frontier, seed


def _fresh(connect, loop, model):
    fresh = PostgresScientificLearningLoop(
        connect,
        model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
        config=loop._config,
    )
    return BackgroundLearningWorker(connect, fresh, PostgresRetrieval(connect)), fresh


def test_pending_publication_survives_bounded_yield_and_worker_restart(
    connection_factory, pending_stage
):
    worker, loop, principal, model = pending_stage()
    yielded = worker.run_once(principal, max_passes=1)
    pending_seed = model.selected_ids[0][0]
    assert yielded["status"] == "running" and len(yielded["passes"]) == 1
    assert yielded["pending_publication_seed_ids"] == [pending_seed]
    restarted, _ = _fresh(connection_factory, loop, model)
    finished_research = restarted.run_once(principal, max_passes=1)
    assert finished_research["status"] == "publication_pending", finished_research
    assert len(finished_research["passes"]) == model.sessions == 2
    assert finished_research["pending_publication_seed_ids"] == [pending_seed]
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
    assert restarted.run_once(principal)["status"] == "not_due"
    assert model.sessions == 2


@pytest.mark.parametrize("interruption", [None, "inquiry_commit", "seed_completion"])
def test_earlier_pending_pass_recovers_once_after_later_research_and_cold_replays(
    connection_factory, pending_stage, monkeypatch, interruption
):
    worker, loop, principal, model = pending_stage()
    waiting = worker.run_once(principal, max_passes=2)
    assert waiting["status"] == "publication_pending", waiting
    assert len(waiting["passes"]) == model.sessions == 2
    pending_seed = model.selected_ids[0][0]
    later_run = waiting["passes"][1]["learning_run_id"]
    pending_view = model.discovery_requests[1].pending_publication_questions
    assert [(item.seed_id, item.question) for item in pending_view] == [
        (pending_seed, "Does missing rollback ownership predict readiness waits?")
    ]
    assert pending_view[0].question not in model.discovery_requests[1].open_investigation_questions
    frontier, seed = _requests(principal, waiting, waiting["job_id"])
    # Ordinary research skips the acknowledged waiter; exact seed execution retains
    # its explicit, fixed-quota publication recovery semantics.
    assert learning_compat.run_next_seed_with_tools(loop, seed) is None
    explicit = seed.model_copy(update={"seed_id": pending_seed})
    assert (
        learning_compat.run_next_seed_with_tools(loop, explicit).disposition
        == "publication_pending"
    )
    assert len(model.hypothesis_requests) == 4

    model.free_slot()  # supported semantic closure in this owned fixture only
    fresh_model = ScientificModel()

    # Completed research can register/replay without fresh model authority.
    def no_model_admission(stage):
        raise AssertionError("Acknowledged publication recovery needs no model admission")

    fresh_model.preflight_stage = no_model_admission
    fresh_worker, fresh = _fresh(connection_factory, loop, fresh_model)
    if interruption:
        complete = fresh._complete_seed

        def lose_ack(tenant, seed_id, outcome, **options):
            if seed_id == pending_seed:
                if interruption == "seed_completion":
                    complete(tenant, seed_id, outcome, **options)
                raise RuntimeError("lost earlier publication acknowledgement")
            return complete(tenant, seed_id, outcome, **options)

        with patch.object(fresh, "_complete_seed", side_effect=lose_ack):
            interrupted = fresh_worker.resume_failed(principal, waiting["job_id"])
        assert interrupted["status"] == "failed", interrupted
        assert interrupted["recovery_pass_ids"] == [later_run]
    completed = fresh_worker.resume_failed(principal, waiting["job_id"])
    assert completed["status"] == "completed", completed
    assert [item["learning_run_id"] for item in completed["passes"]] == [
        waiting["job_id"],
        later_run,
    ]
    assert completed["pending_publication_seed_ids"] == []
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations "
            "WHERE status='open' AND created_by_run=%s",
            (pending_seed,),
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)
    assert fresh._config.max_open_investigations_per_tenant == 1
    replay = fresh.run_pass_with_tools(frontier, seed)
    assert replay.status == "completed" and replay.replayed
    assert fresh_worker.run_once(principal)["status"] == "not_due"
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests


def test_pending_projection_reuses_authority_without_preparation_and_rechecks_withdrawal(
    connection_factory, pending_stage, monkeypatch
):
    worker, loop, principal, model = pending_stage()
    waiting = worker.run_once(principal, max_passes=2)
    assert waiting["status"] == "publication_pending"
    frontier, seed = _requests(principal, waiting, waiting["job_id"])
    authorize = loop._authorize_learning_state_versions
    checked = []

    def count_authority(request, ids):
        checked.append(set(ids))
        return authorize(request, ids)

    with (
        patch.object(loop, "_authorize_learning_state_versions", side_effect=count_authority),
        patch.object(loop, "_prepare_question", side_effect=AssertionError("no preparation")),
        patch.object(loop, "_load_trajectories", side_effect=AssertionError("no reconstruction")),
        patch.object(
            loop._investigations, "apply_effects", side_effect=AssertionError("read only")
        ),
        loop.capabilities.authorization_boundary(),
    ):
        views = [loop._pending_publication_questions(frontier, seed.snapshot) for _ in range(3)]
    assert views[0] == views[1] == views[2] and len(views[0]) == 1
    assert len(checked) == 1, "The existing operation boundary checks each context's State once"
    pending_seed = model.selected_ids[0][0]
    # Withdraw an original uncited read, not merely selected proposal support.
    context = loop._load_learning_conversation(seed, pending_seed)[1]
    with connection_factory() as connection:
        evidence_id = connection.execute(
            "SELECT basis_evidence_ids[1] "
            "FROM semantic_runs.object_local_state_entry_versions WHERE entry_version_id=%s",
            (context.trajectories[-1].entries[0].entry_version_id,),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(evidence_id),),
        )
    assert loop._pending_publication_questions(frontier, seed.snapshot) == ()
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack


def test_pending_release_preserves_arrival_and_later_claim_during_old_recovery(
    connection_factory, pending_stage, instant, monkeypatch
):
    from fyralis.semantic_loop.learning import LearningRunIndeterminate
    from fyralis.semantic_loop.learning_pending import enqueue_work
    from tests.semantic_loop.test_background_learning_concurrency import _objects
    from tests.support.observed_states import _append_connected_observed_states

    worker, loop, principal, model = pending_stage()
    complete = loop._complete_seed
    arrived = []

    def arrive_before_release(tenant, seed_id, outcome, **options):
        if outcome.disposition == "publication_pending" and not arrived:
            with connection_factory() as connection:
                claim = connection.execute(
                    "SELECT subject_object_id,work_key,access_scope_digest "
                    "FROM semantic_runs.learning_pending_work WHERE seed_id=%s "
                    "AND work_kind='subject' ORDER BY work_key LIMIT 1",
                    (seed_id,),
                ).fetchone()
                assert claim is not None, (
                    seed_id,
                    connection.execute(
                        "SELECT work_key,subject_object_id,seed_id,claimed_by_run "
                        "FROM semantic_runs.learning_pending_work"
                    ).fetchall(),
                )
                subject_id, key, scope = claim
            workflow, projects = _objects(connection_factory, model.registry, tenant, principal)
            project = next(item for item in projects if str(item.object_id) == subject_id)
            _append_connected_observed_states(
                connection_factory,
                instant,
                model.ledger,
                model.registry,
                tenant,
                principal,
                workflow,
                (project,),
                loop._object_states,
            )
            with (
                connection_factory() as connection,
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                source = cursor.execute(
                    "SELECT entry_version_id,learning_sequence "
                    "FROM semantic_runs.object_local_state_entry_versions "
                    "WHERE object_id=%s ORDER BY learning_sequence DESC LIMIT 1",
                    (subject_id,),
                ).fetchone()
                enqueue_work(
                    cursor,
                    (str(tenant), LEARNING_SCOPE, scope),
                    key=key,
                    kind="subject",
                    sources=[source],
                    subject=subject_id,
                )
                arrived.append((source["entry_version_id"], key))
        return complete(tenant, seed_id, outcome, **options)

    monkeypatch.setattr(loop, "_complete_seed", arrive_before_release)
    waiting = worker.run_once(principal, max_passes=2)
    assert waiting["status"] == "publication_pending", waiting.get("error", waiting)
    new_version, key = arrived[0]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_entry_version_ids,seed_id FROM semantic_runs.learning_pending_work "
            "WHERE work_key=%s",
            (key,),
        ).fetchone() == ([new_version], None)

    class PauseNewResearch(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **options):
            question = prepare(select(self.discover_learning(request))[0])
            question.explain("A later observation needs a discriminating history read.")
            question.checkpoint_budget({"tool": "search_state_history", "arguments": {}})
            raise LearningBudgetPaused("Hold the later exact intake claim")

    later_model = PauseNewResearch()
    later_worker, later_loop = _fresh(connection_factory, loop, later_model)
    _batches(connection_factory, principal, 6, 10)
    later = later_worker.run_once(principal)
    assert later["status"] == "budget_paused", later
    with connection_factory() as connection:
        newer_claim = connection.execute(
            "SELECT source_entry_version_ids,claimed_source_ids,seed_id "
            "FROM semantic_runs.learning_pending_work WHERE work_key=%s",
            (key,),
        ).fetchone()
    assert newer_claim[0] == newer_claim[1] == [new_version] and newer_claim[2]
    _, paused_request = _requests(principal, later, later["job_id"])
    with pytest.raises(LearningRunIndeterminate, match="no acknowledged submission"):
        learning_compat.run_next_seed_with_tools(later_loop, paused_request)
    model.free_slot()
    fresh_model = ScientificModel()
    recovering_worker, _ = _fresh(connection_factory, later_loop, fresh_model)
    recovered = recovering_worker.resume_failed(principal, waiting["job_id"])
    assert recovered["status"] == "completed", recovered
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT source_entry_version_ids,claimed_source_ids,seed_id "
                "FROM semantic_runs.learning_pending_work WHERE work_key=%s",
                (key,),
            ).fetchone()
            == newer_claim
        )
        assert connection.execute(
            "SELECT status FROM semantic_runs.background_learning_jobs WHERE job_id=%s",
            (later["job_id"],),
        ).fetchone() == ("budget_paused",)
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
