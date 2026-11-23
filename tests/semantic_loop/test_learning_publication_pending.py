"""An acknowledged inquiry result waits for capacity without repeating research."""

import json
from unittest.mock import patch

import pytest

from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import PostgresRunJournal, learning_compat
from fyralis.semantic_loop.investigations import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
)
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    PostgresScientificLearningLoop,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def full_pool(loop, request, object_registry, evidence_ledger, connection_factory, *, count=1_000):
    tenant = request.tenant_id
    owner = register_object(object_registry, tenant, "Capacity fixture", ObjectKind.PROJECT)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="capacity-fixture",
        item="original",
        content="Capacity fixture holds independent numbered cases with recorded closure outcomes.",
    )
    bind_objects(object_registry, evidence, (owner,), request.principal)
    context = _run(
        loop._retrieval,
        PostgresRunJournal(connection_factory),
        tenant,
        request.principal,
        evidence,
        "capacity-fixture-open",
    )
    receipt = loop._investigations.apply_effects(
        tenant,
        RunId("capacity-fixture-open"),
        tuple(
            _open_effect(
                effect_ordinal=i,
                question=f"What is the recorded outcome for Capacity fixture case {i}?",
                resolution_need=f"The recorded closure outcome for numbered case {i}.",
                seed_evidence_ids=(evidence.evidence_id,),
                focus_object_ids=(owner.object_id,),
            )
            for i in range(1, count + 1)
        ),
        (),
        principal=request.principal,
        snapshot=context.snapshot,
        max_open=1_000,
        inactivity_window=10_000,
    )
    assert len(receipt.opened_investigation_ids) == count

    def free_slot():
        closure_context = _run(
            loop._retrieval,
            PostgresRunJournal(connection_factory),
            tenant,
            request.principal,
            evidence,
            "capacity-fixture-close",
        )
        loop._investigations.apply_effects(
            tenant,
            RunId("capacity-fixture-close"),
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=receipt.opened_investigation_ids[0],
                    disposition=InvestigationDisposition.RESOLVED,
                    reason="The fixture's recorded closure outcome settles this numbered case.",
                    evidence_ids=(evidence.evidence_id,),
                    matched_evidence_sequence=evidence.evidence_sequence,
                ),
            ),
            principal=request.principal,
            snapshot=closure_context.snapshot,
            max_open=1_000,
            inactivity_window=10_000,
        )

    return free_slot


def restart(loop, model):
    return PostgresScientificLearningLoop(
        loop._connect,
        model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
    )


@pytest.mark.parametrize("interruption", [None, "inquiry_commit", "seed_completion"])
def test_full_pool_recovery_uses_acknowledged_research(
    connection_factory, instant, evidence_ledger, object_registry, tenant, interruption
):
    model = ScientificModel(investigate=True, search_first=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    waiting = loop.run_pass_with_tools(frontier, request)
    assert waiting.status == "publication_pending"
    assert waiting.outcomes[0].disposition == "publication_pending"
    assert waiting.pending_publication_seed_ids == (waiting.outcomes[0].seed_id,)
    assert waiting.outcomes[0].investigation_ids == ()
    assert waiting.outcomes[0].search_count == 1
    calls = (len(model.discovery_requests), len(model.hypothesis_requests))
    fresh_model = ScientificModel(investigate=True)
    fresh = restart(loop, fresh_model)
    again = fresh.run_pass_with_tools(frontier, request)
    assert again.status == "publication_pending"
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1_000,)
        assert c.execute(
            "SELECT status,terminal_outcome FROM semantic_runs.learning_seeds"
        ).fetchone() == ("testing", None)
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.attempts WHERE status='inflight'"
        ).fetchone() == (0,)
    free_slot()
    if interruption:
        complete = fresh._complete_seed

        def interrupted(*args, **kwargs):
            if interruption == "seed_completion":
                complete(*args, **kwargs)
            raise RuntimeError("lost publication acknowledgement")

        with (
            patch.object(fresh, "_complete_seed", side_effect=interrupted),
            pytest.raises(RuntimeError, match="lost publication acknowledgement"),
        ):
            fresh.run_pass_with_tools(frontier, request)
    published = fresh.run_pass_with_tools(frontier, request)
    assert published.status == "completed" and published.replayed
    assert published.outcomes[0].disposition == "investigation"
    assert published.outcomes[0].reason == waiting.outcomes[0].reason
    assert len(published.outcomes[0].investigation_ids) == 1
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with patch.object(fresh_model, "run_learning_pass_with_tools", None):
        replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == published.outcomes
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1_000,)


def test_standalone_waits_and_recovers_without_research(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(investigate=True, search_first=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    seed_id = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    exact = request.model_copy(update={"seed_id": seed_id})
    waiting = learning_compat.run_next_seed(loop, exact)
    assert waiting.disposition == "publication_pending"
    assert not loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )
    fresh_model = ScientificModel(investigate=True)
    fresh = restart(loop, fresh_model)
    assert learning_compat.run_next_seed(fresh, exact).disposition == "publication_pending"
    free_slot()
    published = learning_compat.run_next_seed(fresh, exact)
    assert published.disposition == "investigation" and published.reason == waiting.reason
    assert learning_compat.run_next_seed(fresh, exact).replayed
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as c:
        assert c.execute("SELECT error_code FROM semantic_runs.learning_seeds").fetchone() == (
            None,
        )


class CapacityPairModel(ScientificModel):
    def __init__(self, *, pause=False):
        super().__init__()
        self.seed_count = 2
        self.sessions = 0
        self.ids = ()
        self.pause = pause
        self.receipts = []

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        from fyralis.semantic_loop.scientific_learning import LearningBudgetPaused

        self.sessions += 1
        if resume_seed_ids is None:
            self.ids = select(self.discover_learning(request))
        ids = self.ids if resume_seed_ids is None else resume_seed_ids
        if resume_seed_ids is not None:
            assert ids == (self.ids[1],)
        for seed_id in ids:
            question = prepare(seed_id)
            if self.pause and resume_seed_ids is None and seed_id == self.ids[1]:
                question.explain("The second question is still being investigated.")
                question.checkpoint_budget({"tool": "search_state_history", "arguments": {}})
                raise LearningBudgetPaused("actual resource checkpoint")
            self.investigate = seed_id == self.ids[0]
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            self.receipts.append(question.submit(output))


@pytest.mark.parametrize("pause", [False, True])
def test_pending_publication_preserves_siblings_and_real_budget_pause(
    connection_factory, instant, evidence_ledger, object_registry, tenant, pause
):
    model = CapacityPairModel(pause=pause)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    waiting = loop.run_pass_with_tools(frontier, request)
    assert model.receipts[0]["status"] == "publication_pending"
    assert waiting.pending_publication_seed_ids == (model.ids[0],)
    if pause:
        assert waiting.status == "budget_paused" and waiting.paused_seed_ids == (model.ids[1],)
        waiting = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert waiting.status == "publication_pending" and not waiting.paused_seed_ids
    assert [o.disposition for o in waiting.outcomes] == ["publication_pending", "no_candidate"]
    calls = len(model.hypothesis_requests)
    free_slot()
    published = loop.run_pass_with_tools(frontier, request)
    assert published.status == "completed"
    assert [o.disposition for o in published.outcomes] == ["investigation", "no_candidate"]
    assert len(model.hypothesis_requests) == calls == 2
    assert model.sessions == (2 if pause else 1)


def test_waiting_publication_reauthorizes_original_evidence(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(investigate=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    waiting = loop.run_pass_with_tools(frontier, request)
    assert waiting.status == "publication_pending"
    context = loop._load_learning_conversation(request, waiting.outcomes[0].seed_id)[1]
    with connection_factory() as c:
        acknowledged = c.execute(
            "SELECT response_json FROM semantic_runs.attempts "
            "WHERE semantic_run_id=%s ORDER BY attempt_number DESC LIMIT 1",
            (waiting.outcomes[0].seed_id,),
        ).fetchone()[0]
    output = LearningHypothesisOutput.model_validate_json(json.dumps(acknowledged))
    effect = loop._new_inquiry_effect(request, context, output)
    free_slot()
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE evidence_id=ANY(%s)",
            (list(effect.seed_evidence_ids),),
        )

    def canonical_rows():
        with connection_factory() as connection:
            return tuple(
                connection.execute(
                    f"SELECT to_jsonb(record) FROM semantic_runs.{table} record "
                    "ORDER BY to_jsonb(record)::text"
                ).fetchall()
                for table in (
                    "investigations",
                    "investigation_seed_evidence",
                    "investigation_opening_admissions",
                    "object_local_state_effects",
                    "object_local_state_entry_versions",
                )
            )

    before = canonical_rows()
    fresh_model = ScientificModel()
    # Native whole-pass recovery preserves an inaccessible sibling as pending; it does not
    # publish it or expose its lower-level authority exception as a completed answer.
    with pytest.raises(LearningRunIndeterminate, match="pending questions"):
        restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    assert canonical_rows() == before
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (999,)


def test_worker_stops_and_explicitly_recovers_pending_publication(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from fyralis.app.learning_worker import BackgroundLearningWorker
    from fyralis.retrieval import PostgresRetrieval
    from tests.support.app_background_learning import _batches

    model = ScientificModel(investigate=True)
    loop, _, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    _batches(connection_factory, request.principal, 1, 5)
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    waiting = worker.run_once(request.principal)
    assert waiting["status"] == "publication_pending"
    assert worker.inspect_job(request.principal, waiting["job_id"])["resumable"]
    assert worker.run_once(request.principal)["status"] == "not_due"
    calls = (len(model.discovery_requests), len(model.hypothesis_requests))
    again = worker.resume_failed(request.principal, waiting["job_id"])
    assert again["status"] == "publication_pending"
    free_slot()
    fresh_model = ScientificModel()
    fresh_worker = BackgroundLearningWorker(
        connection_factory, restart(loop, fresh_model), PostgresRetrieval(connection_factory)
    )
    published = fresh_worker.resume_failed(request.principal, waiting["job_id"])
    assert published["status"] == "completed"
    assert len(published["seed_outcomes"][0]["investigation_ids"]) == 1
    assert calls == (len(model.discovery_requests), len(model.hypothesis_requests))
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    assert fresh_worker.run_once(request.principal)["status"] == "not_due"
