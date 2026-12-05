"""Known native host faults checkpoint without relabeling the fault as a budget."""

import json
from unittest.mock import patch

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.learning_receipts import compact_learning_result
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


class HostFaultModel(PassModel):
    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        self.sessions += 1
        if resume_seed_ids is None:
            self.ids = select(self.discover_learning(request))
            ids = self.ids
        else:
            assert resume_seed_ids == (self.ids[1],)
            ids = resume_seed_ids
        for seed_id in ids:
            question = prepare(seed_id)
            if seed_id == self.ids[1] and resume_seed_ids is None:
                question.explain("Partial research retained across the verified host repair.")
                raise SemanticHostDefect("Oversized Learning delivery has no native read owner")
            if resume_seed_ids is not None:
                assert question.current().budget_checkpoint["reason"] == "host_repair"
                assert question.current().working_explanation == (
                    "Partial research retained across the verified host repair."
                )
            self.write = seed_id == self.ids[0]
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            question.submit(output)


@pytest.mark.parametrize("ambiguous_publication", [False, True])
def test_native_host_repair_checkpoint_handoff_and_remaining_research(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    ambiguous_publication,
):
    model = HostFaultModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    profile = {"config": {}, "provider": {"kind": "scripted-native-host-repair"}}
    worker = BackgroundLearningWorker(
        connection_factory,
        loop,
        PostgresRetrieval(connection_factory),
        execution_profile=profile,
    )
    _batches(connection_factory, seed.principal, 1, 5)
    failed = worker.run_once(
        seed.principal,
        fallback_owner_object_id=seed.fallback_owner_object_id,
        max_passes=1,
    )
    assert failed["status"] == "failed" and failed["error_type"] == "SemanticHostDefect"
    persisted_failure = compact_learning_result(failed)
    assert model.sessions == 1
    job = worker._scoped_job(seed.principal, failed["job_id"])
    inspection = worker.inspect_job(seed.principal, job["job_id"])
    assert not inspection["resumable"]
    assert inspection["blockers"] == ("unfinished native provider or publication boundary",)
    frontier = frontier.model_copy(
        update={
            "learning_run_id": RunId(failed["passes"][-1]["learning_run_id"]),
            "learning_scope": failed["learning_scope"],
            "observed_through_sequence": job["observed_through_sequence"],
        }
    )
    seed = seed.model_copy(
        update={
            "learning_scope": failed["learning_scope"],
            "snapshot": RetrievalSnapshot.model_validate_json(json.dumps(job["snapshot"])),
            "observed_through_sequence": job["observed_through_sequence"],
        }
    )
    with connection_factory() as c:
        before = c.execute(
            "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE learning_run_id=%s ORDER BY seed_ordinal",
            (str(frontier.learning_run_id),),
        ).fetchall()
        issued = c.execute(
            "SELECT issued_digest FROM semantic_runs.learning_conversations WHERE seed_id=%s",
            (model.ids[1],),
        ).fetchone()[0]
        assert [r[1] for r in before] == ["completed", "testing"]
        assert c.execute(
            "SELECT status,budget_checkpoint FROM semantic_runs.learning_passes "
            "WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone() == ("inflight", None)
        if ambiguous_publication:
            c.execute(
                "UPDATE semantic_runs.attempts SET publication_review=%s WHERE semantic_run_id=%s",
                (
                    Jsonb(
                        {
                            "version": 1,
                            "status": "inflight",
                            "research_digest": "0" * 64,
                            "request_json": {},
                            "request_digest": "0" * 64,
                        }
                    ),
                    model.ids[1],
                ),
            )
    pending = {
        "tool": "verified_host_repair",
        "arguments": {
            "failure": "SemanticHostDefect",
            "repair": "native read owner restored",
        },
    }
    receipt = loop._checkpoint_native_budget(frontier, model.ids, pending)
    assert receipt["checkpoint"]["reason"] == "host_repair"
    assert receipt["checkpoint"]["paused_seed_ids"] == [model.ids[1]]
    assert receipt["checkpoint"]["issued_context_digests"] == {model.ids[1]: issued}

    def no_model(*args, **kwargs):
        raise AssertionError("Native repair handoff/replay must use zero inference")

    with patch.object(model, "run_learning_pass_with_tools", side_effect=no_model) as forbidden:
        paused = loop._finish_native_pass(frontier, seed, replayed=True)
        assert paused.status == "budget_paused" and len(paused.outcomes) == 1
        if ambiguous_publication:
            blocked = worker.inspect_job(seed.principal, job["job_id"])
            assert not blocked["resumable"]
            assert blocked["blockers"] == (
                "publication review has an unresolved or rejected dispatch",
            )
            with pytest.raises(ValueError, match="Learning recovery refused"):
                worker.resume_failed(seed.principal, job["job_id"], max_passes=1)
            assert forbidden.call_count == 0
            assert worker._scoped_job(seed.principal, job["job_id"])["result"] == persisted_failure
            return
        assert worker.inspect_job(seed.principal, job["job_id"])["resumable"]
        handoff = worker.resume_failed(seed.principal, job["job_id"], max_passes=1)
        assert handoff["status"] == "budget_paused" and forbidden.call_count == 0
    preserved = worker._scoped_job(seed.principal, job["job_id"])
    assert preserved["snapshot"] == job["snapshot"]
    assert preserved["execution_profile"] == profile
    assert preserved["recovery_history"][0] == persisted_failure
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (model.ids[0],),
            ).fetchone()
            == before[0]
        )
        assert (
            c.execute(
                "SELECT issued_digest FROM semantic_runs.learning_conversations WHERE seed_id=%s",
                (model.ids[1],),
            ).fetchone()[0]
            == issued
        )
    done = worker.resume_failed(seed.principal, job["job_id"], max_passes=1)
    assert done["status"] == "completed" and model.sessions == 2
    completed = worker._scoped_job(seed.principal, job["job_id"])
    assert completed["snapshot"] == job["snapshot"]
    assert completed["execution_profile"] == profile
    assert completed["recovery_history"][0] == persisted_failure
    with patch.object(model, "run_learning_pass_with_tools", side_effect=no_model) as forbidden:
        replay = loop.run_pass_with_tools(frontier, seed)
        assert replay.replayed and replay.status == "completed"
        assert len(replay.outcomes) == 2 and forbidden.call_count == 0
