"""A failed worker must not reserve an inquiry forever or bypass an unfinished write."""

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.object_states import _access_scope_digest
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
)
from fyralis.workflows.batch_store import _digest
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("reservation", ["failed", "running", "inflight", "journaled"])
def test_failed_job_releases_only_settled_unwritten_resumption(
    connection_factory, instant, evidence_ledger, object_registry, tenant, reservation
):
    model = ScientificModel(investigate=True)
    loop, _, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    principal = seed.principal
    _batches(connection_factory, principal, 1, 5)
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    job = worker._claim(principal, _access_scope_digest(principal), _digest(principal))
    frontier = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=principal,
        learning_scope="company",
        learning_run_id=RunId(job["job_id"]),
    )
    first = learning_compat.run_frontier_once(loop, frontier)
    outcome = learning_compat.run_next_seed(
        loop,
        seed.model_copy(
            update={
                "learning_scope": "company",
                "seed_id": first.seed_ids[0],
            }
        ),
    )
    inquiry_id = outcome.investigation_ids[0]
    with connection_factory() as c:
        if reservation != "running":
            c.execute(
                "UPDATE semantic_runs.background_learning_jobs SET status='failed',"
                "result=%s,completed_at=now() WHERE job_id=%s",
                (Jsonb({"status": "failed"}), job["job_id"]),
            )
        c.execute(
            """INSERT INTO semantic_runs.learning_seeds
            (tenant_id,seed_id,learning_run_id,learning_scope,access_scope_digest,seed_ordinal,
             seed_digest,seed_json,status,semantic_run_id,created_at,updated_at)
            SELECT tenant_id,'stranded',%s,learning_scope,access_scope_digest,2,
                   seed_digest,seed_json || %s,'testing',semantic_run_id,created_at,updated_at
            FROM semantic_runs.learning_seeds WHERE seed_id=%s""",
            (job["job_id"], Jsonb({"resume_investigation_id": inquiry_id}), first.seed_ids[0]),
        )
        if reservation == "inflight":
            c.execute(
                "UPDATE semantic_runs.attempts SET status='inflight',response_json=NULL,"
                "response_digest=NULL,completed_at=NULL WHERE semantic_run_id=%s",
                (first.seed_ids[0],),
            )
        if reservation == "journaled":
            c.execute(
                "UPDATE semantic_runs.learning_seeds SET state_transition=%s,"
                "state_transition_digest=%s WHERE seed_id='stranded'",
                (Jsonb({}), "a" * 64),
            )
        # Re-expose the same observed fixture to isolate resumption eligibility.
        c.execute(
            "UPDATE semantic_runs.learning_checkpoints SET last_processed_learning_sequence=0"
        )
    learning_compat.run_frontier_once(
        loop, frontier.model_copy(update={"learning_run_id": RunId("after-failure")})
    )
    inquiries = model.discovery_requests[-1].resumable_investigations
    assert (inquiry_id in {i.investigation_id for i in inquiries}) == (reservation == "failed")
    with connection_factory() as c:
        # Historical seed is preserved, not rewritten into a success or retried in place.
        assert c.execute(
            "SELECT status FROM semantic_runs.learning_seeds WHERE seed_id='stranded'"
        ).fetchone() == ("testing",)
