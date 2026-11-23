"""Native product contract: deferred inquiry publication must not stop other research.

This is deliberately a small fixed-quota fixture, not an Alpen/model qualification.
All State, discovery, acknowledgement, capacity admission and worker progress use
their real boundaries. Only the model decisions and the fixture frontier size vary.
"""

from functools import partial

import pytest

from fyralis.app import learning_worker
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop.scientific_learning import (
    LearningBudgetPaused,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
)
from fyralis.semantic_loop.types import SemanticExecutionConfig
from tests.semantic_loop.test_learning_publication_pending import full_pool
from tests.support import semantic_loop_scientific_learning as support
from tests.support.app_background_learning import _batches
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _acknowledged_answer(connect, seed_id):
    """The saved answer and the exact context it acknowledged, without recovery."""
    with connect() as connection:
        return connection.execute(
            "SELECT attempt.status,attempt.response_json,attempt.response_digest,"
            "conversation.issued_context,conversation.issued_digest "
            "FROM semantic_runs.attempts attempt "
            "JOIN semantic_runs.learning_conversations conversation "
            "ON conversation.tenant_id=attempt.tenant_id "
            "AND conversation.seed_id=attempt.semantic_run_id "
            "AND conversation.attempt_number=attempt.attempt_number "
            "WHERE attempt.semantic_run_id=%s",
            (seed_id,),
        ).fetchone()


class PendingThenUnrelatedModel(ScientificModel):
    """One pending inquiry, accepted unrelated results, optional real budget stop."""

    def __init__(self, connect, *, pause=False):
        super().__init__()
        self.seed_count = 2
        self.connect = connect
        self.pause = pause
        self.sessions = 0
        self.selected_ids = []
        self.receipts = []
        self.pending_ack = None

    def discover_learning(self, request):
        output = super().discover_learning(request)
        # Split real chronological intervals so the pending question owns an
        # actual subject claim. Sorting all IDs first groups only the shared
        # connector rows, which would make its claim-release assertion vacuous.
        groups = (request.frontier_entries[:3], request.frontier_entries[3:])
        return output.model_copy(
            update={
                "seeds": tuple(
                    seed.model_copy(
                        update={
                            "source_entry_version_ids": tuple(
                                sorted(item.entry_version_id for item in group)
                            ),
                            "focus_object_ids": tuple(
                                sorted({item.object_id for item in group}, key=str)
                            )[:2],
                        }
                    )
                    for seed, group in zip(output.seeds, groups, strict=True)
                )
            }
        )

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        assert resume_seed_ids is None, "Unrelated research must not restart old questions"
        self.sessions += 1
        ids = select(self.discover_learning(request))
        self.selected_ids.append(ids)
        for ordinal, seed_id in enumerate(ids):
            question = prepare(seed_id)
            if self.pause and self.sessions == 1 and ordinal == 1:
                question.explain("The second bounded question still needs its next history read.")
                question.checkpoint_budget({"tool": "search_state_history", "arguments": {}})
                raise LearningBudgetPaused("An actual acknowledged resource checkpoint")
            self.investigate = self.sessions == 1 and ordinal == 0
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            receipt = question.submit(output)
            self.receipts.append(receipt)
            if self.investigate:
                assert receipt["status"] == "publication_pending", receipt
                self.pending_ack = _acknowledged_answer(self.connect, seed_id)
                assert self.pending_ack[0] == "completed"


@pytest.fixture
def pending_stage(connection_factory, instant, tenant, monkeypatch):
    """Twelve real observations, two six-observation intervals, one fixed Inquiry slot."""
    monkeypatch.setattr(
        support,
        "_seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=6),
    )
    # Bound only this owned fixture before claiming its frozen job. This exercises
    # actual native frontier selection without changing a runtime default or policy.
    monkeypatch.setattr(
        learning_worker,
        "ScientificLearningFrontierRequest",
        partial(ScientificLearningFrontierRequest, max_meaningful_transitions=6),
    )

    def build(*, pause=False):
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
        registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
        model = PendingThenUnrelatedModel(connection_factory, pause=pause)
        initial, _, request = _runtime(connection_factory, instant, ledger, registry, tenant, model)
        loop = PostgresScientificLearningLoop(
            connection_factory,
            model,
            initial._object_states,
            initial._state_writer,
            initial._investigations,
            clock=initial._clock,
            config=SemanticExecutionConfig(max_open_investigations_per_tenant=1),
        )
        model.free_slot = full_pool(loop, request, registry, ledger, connection_factory, count=1)
        model.registry, model.ledger = registry, ledger
        _batches(connection_factory, request.principal, 1, 5)
        worker = BackgroundLearningWorker(
            connection_factory, loop, PostgresRetrieval(connection_factory)
        )
        return worker, loop, request.principal, model

    return build


def _frozen_backlog(connect, job_id):
    with connect() as connection:
        job = connection.execute(
            "SELECT observed_through_sequence,cardinality(batch_ids) "
            "FROM semantic_runs.background_learning_jobs WHERE job_id=%s",
            (job_id,),
        ).fetchone()
        intervals = connection.execute(
            "SELECT learning_run_id,from_learning_sequence,through_learning_sequence "
            "FROM semantic_runs.learning_batches "
            "WHERE learning_run_id=%s OR learning_run_id LIKE %s "
            "ORDER BY from_learning_sequence,learning_run_id",
            (job_id, job_id + ":%"),
        ).fetchall()
        open_ids = connection.execute(
            "SELECT investigation_id FROM semantic_runs.investigations WHERE status='open'"
        ).fetchall()
    return job, intervals, open_ids


def test_pending_inquiry_does_not_stop_unrelated_frozen_backlog(connection_factory, pending_stage):
    worker, loop, principal, model = pending_stage()
    with connection_factory() as connection:
        original_open = connection.execute(
            "SELECT investigation_id FROM semantic_runs.investigations WHERE status='open'"
        ).fetchall()
    result = worker.run_once(principal, max_passes=2)
    assert result["status"] != "failed", result
    assert model.receipts[0]["status"] == "publication_pending"
    assert model.receipts[1]["status"] == "accepted", model.receipts
    pending_seed = model.selected_ids[0][0]
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
    job, intervals, open_ids = _frozen_backlog(connection_factory, result["job_id"])
    assert job[1] == 5, "The actual fifth-batch cadence must freeze one job"
    assert intervals[0][1] == 0 and intervals[0][2] < job[0], (job, intervals)
    first_owners = {str(entry.object_id) for entry in model.discovery_requests[0].frontier_entries}
    with connection_factory() as connection:
        later_project_owners = {
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT entry.object_id "
                "FROM semantic_runs.object_local_state_entry_versions entry "
                "JOIN objects.objects owner ON owner.tenant_id=entry.tenant_id "
                "AND owner.object_id=entry.object_id "
                "WHERE entry.formation_mode='observed' "
                "AND owner.object_kind='project' AND entry.learning_sequence>%s "
                "AND entry.learning_sequence<=%s",
                (intervals[0][2], job[0]),
            ).fetchall()
        }
    assert later_project_owners - first_owners, (
        "The frozen remainder must contain distinct Project State, not just the old question"
    )
    assert open_ids == original_open, "No Inquiry may close or exceed the fixed capacity"
    assert loop._config.max_open_investigations_per_tenant == 1

    # Product assertion: a wholly acknowledged first interval must not prevent the
    # second real native interval from researching this SAME frozen job's backlog.
    assert len(intervals) == 2 and model.sessions == 2, (
        "Inquiry registration blocked unrelated acknowledged research progress: "
        f"status={result['status']}, frozen_through={job[0]}, intervals={intervals}, "
        f"native_sessions={model.sessions}"
    )
    assert intervals[1][1] == intervals[0][2] and intervals[1][2] == job[0]
    first_sources = {
        entry.entry_version_id for entry in model.discovery_requests[0].frontier_entries
    }
    later_sources = {
        entry.entry_version_id for entry in model.discovery_requests[1].frontier_entries
    }
    assert later_sources - first_sources, "The later pass must research new frozen State"
    assert set(model.selected_ids[0]).isdisjoint(model.selected_ids[1])
    assert len(model.hypothesis_requests) == 4, "Each selected question is researched once"
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
    assert any(
        pending_seed in item["learning_pass"]["pending_publication_seed_ids"]
        for item in result["passes"]
        if item.get("learning_pass", {}).get("pending_publication_seed_ids")
    ), "Continued research must preserve the earlier publication obligation"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.learning_pending_work WHERE seed_id=%s",
            (pending_seed,),
        ).fetchone() == (0,), "Only the old acknowledged intake claim should be released"
    assert worker.run_once(principal)["status"] == "not_due"
    assert model.sessions == 2, "Polling must not redo pending or completed model work"


def test_real_budget_checkpoint_still_stops_and_preserves_pending_ack(
    connection_factory, pending_stage
):
    worker, _, principal, model = pending_stage(pause=True)
    result = worker.run_once(principal, max_passes=2)
    assert result["status"] == "budget_paused", result
    assert model.sessions == 1 and len(model.hypothesis_requests) == 1
    pending_seed, paused_seed = model.selected_ids[0]
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
    assert result["learning_pass"]["pending_publication_seed_ids"] == [pending_seed]
    assert result["learning_pass"]["paused_seed_ids"] == [paused_seed]
    job, intervals, open_ids = _frozen_backlog(connection_factory, result["job_id"])
    assert len(intervals) == 1 and intervals[0][2] < job[0] and len(open_ids) == 1
    with connection_factory() as connection:
        status, checkpoint, checkpoints = connection.execute(
            "SELECT status,budget_checkpoint,budget_checkpoints "
            "FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (result["job_id"],),
        ).fetchone()
        assert status == "budget_paused" and checkpoint and checkpoints == [checkpoint]
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.learning_pending_work "
                "WHERE seed_id=%s AND cardinality(claimed_source_ids)>0",
                (paused_seed,),
            ).fetchone()[0]
            > 0
        ), "An unfinished research claim must not be released"
    # A stopped native budget boundary is reported honestly, rather than not-due work.
    assert worker.run_once(principal)["status"] == "budget_paused"
    assert model.sessions == 1
    assert _acknowledged_answer(connection_factory, pending_seed) == model.pending_ack
