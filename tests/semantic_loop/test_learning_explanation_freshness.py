"""Research reads preserve a working draft; final meaning uses the current context."""

import pytest

from fyralis.semantic_loop.scientific_learning import (
    LearningBudgetPaused,
    LearningHypothesisOutput,
    learning_explanation_current,
)
from tests.semantic_loop.test_learning_local_settlement import _case
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_native_learning_effect import capability_review
from tests.support.semantic_loop_scientific_learning import ScientificModel


class FreshnessModel(ScientificModel):
    def __init__(self, *, matched, interrupt):
        super().__init__()
        self.matched = matched
        self.interrupt = interrupt
        self.explanation_calls = 0

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        ids = resume_seed_ids or select(self.discover_learning(request))
        question = prepare(ids[0])
        output = LearningHypothesisOutput(
            decision="no_candidate",
            reason="Retain unresolved inquiry.",
            capability_review=(
                capability_review(question.current())
                if question.current().capability_review_required
                else None
            ),
        )
        if resume_seed_ids:
            context = question.current()
            assert context.inquiry_lookup_deliveries
            assert learning_explanation_current(context)
            assert context.working_explanation == "Initial qualified understanding."
            question.submit(output)
            return
        question.explain("Initial qualified understanding.")
        self.explanation_calls += 1
        question.search(("Which releases have contrary rollback ownership outcomes?",))
        assert learning_explanation_current(question.current())
        entry = question.current().trajectories[0].entries[0]
        cursor = 0
        while True:
            page = question.read_history(entry.entry_version_id, after_sequence=cursor)
            if page["next_after_sequence"] is None:
                break
            cursor = page["next_after_sequence"]
        cursor = 0
        while True:
            page = question.read_source(entry.source_metadata[0].source_locator, offset=cursor)
            if page["next_offset"] is None:
                break
            cursor = page["next_offset"]
        assert learning_explanation_current(question.current())
        assert question.current().working_explanation == "Initial qualified understanding."
        inquiry = question.current().investigation
        payload = {
            "question": inquiry.question if self.matched else "Absent audit-only inquiry",
            "resolution_need": inquiry.resolution_need if self.matched else "Absent audit need",
            "focus_objects": [],
        }
        for _ in range(2):
            lookup = question.lookup_investigations(payload)
            assert bool(lookup["items"]) == self.matched
            context = question.current()
            assert learning_explanation_current(context)
        if self.interrupt:
            question.checkpoint_budget(
                {
                    "tool": "submit_learning_result",
                    "arguments": {
                        "seed_id": ids[0],
                        "result": {"decision": output.decision, "reason": output.reason},
                    },
                }
            )
            raise LearningBudgetPaused("resource checkpoint after lookup bookkeeping")
        question.submit(output)


@pytest.mark.parametrize("matched", [False, True])
@pytest.mark.parametrize("interrupt", [False, True])
def test_lookup_preserves_fresh_explanation_and_unresolved_inquiry_through_resume(
    connection_factory, instant, evidence_ledger, object_registry, tenant, matched, interrupt
):
    model = FreshnessModel(matched=matched, interrupt=interrupt)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    if interrupt:
        paused = loop.run_pass_with_tools(frontier, request)
        assert paused.status == "budget_paused"
        loop = restart(loop)
    result = loop.run_pass_with_tools(frontier, request, resume_budget_paused=interrupt)
    assert result.status == "completed"
    assert result.outcomes[0].disposition == "no_candidate"
    assert model.explanation_calls == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == ("open",)
    assert restart(loop).run_pass_with_tools(frontier, request).replayed
