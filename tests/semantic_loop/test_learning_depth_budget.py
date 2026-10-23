"""Deep native research and explicit resource checkpoints over the production journals."""

import pytest

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.providers.learning_material import material_context
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from fyralis.semantic_loop.scientific_learning import LearningBudgetPaused
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


class DeepModel(PassModel):
    def __init__(self, *, pause=True):
        super().__init__()
        self.pause = pause
        self.ids = ()
        self.resumed_context = None
        self.paused_search_count = 4
        self.pause_again = False

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        self.sessions += 1
        if resume_seed_ids is None:
            self.ids = select(self.discover_learning(request))
            ids = self.ids
        else:
            ids = resume_seed_ids
            assert ids == (self.ids[1],)
        for seed_id in ids:
            question = prepare(seed_id)
            assert question.current().search_round_limit is None
            if seed_id == self.ids[1]:
                if resume_seed_ids is not None:
                    self.resumed_context = question.current()
                    assert len(question.current().search_rounds) == self.paused_search_count
                    assert (
                        question.current().working_explanation
                        == "A partial dependency explanation."
                    )
                    assert (
                        question.current().budget_checkpoint["pending_tool"]["tool"]
                        == "search_state_history"
                    )
                target = self.paused_search_count + 2 if resume_seed_ids else 4
                while len(question.current().search_rounds) < target:
                    n = len(question.current().search_rounds) + 1
                    question.search(
                        (f"Check readiness and rollback ownership, lead {n}.",),
                        rationale=f"Investigate lead {n}.",
                    )
                if self.pause and (resume_seed_ids is None or self.pause_again):
                    self.paused_search_count = len(question.current().search_rounds)
                    if resume_seed_ids is not None:
                        self.pause_again = False
                    question.explain("A partial dependency explanation.")
                    receipt = question.checkpoint_budget(
                        {
                            "tool": "search_state_history",
                            "arguments": {
                                "seed_id": seed_id,
                                "questions": ["Follow the next dependency."],
                            },
                        }
                    )
                    assert receipt["status"] == "budget_paused"
                    with pytest.raises(SemanticRunConflict, match="closed or budget-paused"):
                        question.search(("Another read after the checkpoint.",))
                    with pytest.raises(SemanticRunConflict, match="closed or budget-paused"):
                        question.reject({}, "Cannot settle interrupted research.")
                    raise LearningBudgetPaused("resource allowance reached")
            self.write = seed_id == self.ids[0]
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            question.submit(output)


@pytest.fixture
def deep_runtime(connection_factory, instant, evidence_ledger, object_registry, tenant):
    model = DeepModel()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    return loop, frontier, request, model


@pytest.mark.parametrize("historical_counter", [False, True])
def test_budget_pause_retains_sibling_and_resumes_beyond_three_searches(
    deep_runtime, connection_factory, historical_counter
):
    loop, frontier, request, model = deep_runtime
    paused = loop.run_pass_with_tools(frontier, request)
    assert paused.status == "budget_paused"
    assert len(paused.outcomes) == 1 and paused.outcomes[0].disposition == "learned_belief"
    assert paused.paused_seed_ids == (model.ids[1],)
    assert not loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )
    assert loop.run_pass_with_tools(frontier, request).status == "budget_paused"
    assert model.sessions == 1
    if historical_counter:
        with connection_factory() as connection:
            connection.execute("UPDATE semantic_runs.learning_passes SET provider_sessions=0")
    resumed = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert resumed.status == "completed" and not resumed.paused_seed_ids
    assert resumed.outcomes[0] == paused.outcomes[0].model_copy(update={"replayed": True})
    assert resumed.outcomes[1].search_count == 6
    assert model.sessions == 2 and len(model.discovery_requests) == 1
    assert resumed.provider_sessions == 2
    assert model.resumed_context is not None
    assert material_context(model.resumed_context).remaining_search_rounds is None
    assert len(model.resumed_context.search_rounds) == 4
    with connection_factory() as connection:
        checkpoints = connection.execute(
            "SELECT budget_checkpoints FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
        assert len(checkpoints) == 1
        assert checkpoints[0]["pending_tool"]["arguments"]["questions"] == [
            "Follow the next dependency."
        ]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.searches WHERE semantic_run_id=%s", (model.ids[1],)
        ).fetchone() == (6,)
    replay = loop.run_pass_with_tools(frontier, request)
    assert replay.replayed and model.sessions == 2


def test_worker_budget_pause_is_explicit_and_does_not_auto_spend_another_session(
    deep_runtime, connection_factory
):
    loop, _, request, model = deep_runtime
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    _batches(connection_factory, request.principal, 1, 5)
    paused = worker.run_once(
        request.principal, fallback_owner_object_id=request.fallback_owner_object_id
    )
    assert paused["status"] == "budget_paused"
    inspection = worker.inspect_job(request.principal, paused["job_id"])
    assert inspection["resumable"] and inspection["status"] == "budget_paused"
    assert worker.run_once(request.principal)["status"] == "not_due"
    assert model.sessions == 1
    resumed = worker.resume_failed(request.principal, paused["job_id"], max_passes=1)
    assert resumed["status"] == "completed", resumed
    assert len(worker.inspect_job(request.principal, paused["job_id"])["previous_failures"]) == 1
    assert len(model.discovery_requests) == 1 and model.sessions == 2


def test_repeated_resource_checkpoints_keep_the_entire_research_history(
    deep_runtime, connection_factory
):
    loop, frontier, request, model = deep_runtime
    loop.run_pass_with_tools(frontier, request)
    model.pause_again = True
    second = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert second.status == "budget_paused" and model.sessions == 2
    completed = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert completed.status == "completed"
    assert completed.outcomes[1].search_count == 8
    assert model.sessions == 3 and len(model.discovery_requests) == 1
    with connection_factory() as connection:
        checkpoints = connection.execute(
            "SELECT budget_checkpoints FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    assert len(checkpoints) == 2
    assert all(checkpoint["paused_seed_ids"] == [model.ids[1]] for checkpoint in checkpoints)


def test_changed_checkpoint_cannot_restart_research(deep_runtime, connection_factory):
    loop, frontier, request, model = deep_runtime
    loop.run_pass_with_tools(frontier, request)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.learning_conversations SET issued_digest=%s WHERE seed_id=%s",
            ("0" * 64, model.ids[1]),
        )
    assert loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )
    with pytest.raises(LearningRunIndeterminate, match="resumption refused"):
        loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert model.sessions == 1


def test_revoked_evidence_blocks_resumption_before_another_model_session(
    deep_runtime, connection_factory
):
    loop, frontier, request, model = deep_runtime
    loop.run_pass_with_tools(frontier, request)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['secret'] WHERE tenant_id=%s",
            (str(request.tenant_id),),
        )
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert model.sessions == 1


@pytest.mark.parametrize(
    "version", ["scientific-learning-v36", "scientific-learning-v37", "scientific-learning-v38"]
)
def test_historical_paused_context_resumes_without_rewriting_its_contract(
    deep_runtime, connection_factory, version
):
    loop, frontier, request, model = deep_runtime
    run = model.run_learning_pass_with_tools

    def historical_run(discovery, select, prepare, *, resume_seed_ids=None):
        def historical_select(output):
            seed_ids = select(output)
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE semantic_runs.learning_batches SET contract_version=%s "
                    "WHERE learning_run_id=%s",
                    (version, str(discovery.learning_run_id)),
                )
            return seed_ids

        return run(discovery, historical_select, prepare, resume_seed_ids=resume_seed_ids)

    model.run_learning_pass_with_tools = historical_run
    paused = loop.run_pass_with_tools(frontier, request)
    assert paused.status == "budget_paused"
    with connection_factory() as connection:
        issued = connection.execute(
            "SELECT issued_context FROM semantic_runs.learning_conversations WHERE seed_id=%s",
            (model.ids[1],),
        ).fetchone()[0]
    assert bool(issued.get("complete_reads_enabled")) == (version != "scientific-learning-v36")
    assert "history_read_receipts" not in issued and "source_read_pages" not in issued
    assert not loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )
    done = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert done.status == "completed" and model.sessions == 2
    assert model.resumed_context.complete_reads_enabled == (version != "scientific-learning-v36")
    assert done.outcomes[1].search_count == 6
    assert loop.run_pass_with_tools(frontier, request).replayed and model.sessions == 2
    with connection_factory() as connection:
        stored_version = connection.execute(
            "SELECT contract_version FROM semantic_runs.learning_batches WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    assert stored_version == version
