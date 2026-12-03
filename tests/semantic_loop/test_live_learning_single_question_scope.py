"""Qualification restriction keeps native recovery and sibling checkpoint ownership."""

import pytest

from tests.support.live_learning_scope import run_single_saved_question
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_one_saved_question_completes_and_native_checkpoint_keeps_queued_sibling(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class ScopedModel(ScientificModel):
        seed_count = 2
        target = None
        original_ids = ()
        resume = False

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            if not self.resume:
                self.original_ids = select(self.discover_learning(discovery))
                self.target = self.original_ids[0]
                question = prepare(self.target)
                assert question.checkpoint_budget is not None
                question.checkpoint_budget({"tool": "qualification_initial_boundary"})
                assert status() == "budget_paused"
                return
            assert tuple(options["resume_seed_ids"]) == self.original_ids
            run_single_saved_question(
                self.backend,
                discovery,
                select,
                prepare,
                target_seed_id=self.target,
                pass_status=status,
                evidence=self.scope_evidence,
                **options,
            )

    model = ScopedModel()
    model.seed_count = 2
    model.scope_evidence = {}
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    def status():
        with connection_factory() as connection:
            raw, checkpoint = connection.execute(
                "SELECT status,budget_checkpoint FROM semantic_runs.learning_passes "
                "WHERE learning_run_id=%s",
                (str(frontier.learning_run_id),),
            ).fetchone()
            return "budget_paused" if checkpoint is not None else raw

    def seeds():
        with connection_factory() as connection:
            return connection.execute(
                "SELECT seed_id,status FROM semantic_runs.learning_seeds "
                "WHERE learning_run_id=%s ORDER BY seed_ordinal",
                (str(frontier.learning_run_id),),
            ).fetchall()

    initial = loop.run_pass_with_tools(frontier, request)
    assert initial.status == "budget_paused"
    assert len(initial.paused_seed_ids) == 2
    assert [row[1] for row in seeds()] == ["testing", "queued"]
    target, sibling = model.original_ids

    class FailedBackend:
        def run_learning_pass_with_tools(self, *args, **kwargs):
            raise RuntimeError("provider fault")

    with pytest.raises(RuntimeError, match="provider fault"):
        run_single_saved_question(
            FailedBackend(),
            None,
            None,
            None,
            target_seed_id=target,
            pass_status=lambda: pytest.fail("No post-fault checkpoint"),
            resume_seed_ids=model.original_ids,
        )
    assert [row[1] for row in seeds()] == ["testing", "queued"]

    class Backend:
        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids):
            assert resume_seed_ids == (target,)
            with pytest.raises(ValueError, match="exact saved question"):
                prepare(sibling)
            question = prepare(target)
            output = model.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            question.submit(output)
            assert question.outcome() is not None

    model.backend = Backend()
    model.resume = True
    resumed = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert resumed.status == "budget_paused"
    assert resumed.paused_seed_ids == (sibling,)
    assert [row[1] for row in seeds()] == ["completed", "queued"]
    assert model.scope_evidence["original_resume_seed_ids"] == list(model.original_ids)
    assert model.scope_evidence["operator_checkpointed"]
    assert model.scope_evidence["checkpoint_receipt"]["checkpoint"]["paused_seed_ids"] == [sibling]

    class AlreadyPaused:
        def run_learning_pass_with_tools(self, *args, **kwargs):
            return "resource-paused"

    with connection_factory() as connection:
        before = connection.execute(
            "SELECT budget_checkpoints FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    assert (
        run_single_saved_question(
            AlreadyPaused(),
            None,
            None,
            None,
            target_seed_id=sibling,
            pass_status=status,
            resume_seed_ids=(sibling,),
        )
        == "resource-paused"
    )
    with connection_factory() as connection:
        after = connection.execute(
            "SELECT budget_checkpoints FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    assert after == before
