"""Small successive-pass tripwire: new research prepares once; completion only reads receipts."""

from unittest.mock import patch

from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_scientific_learning import LifecycleScientificModel
from tests.support.observed_states import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)
from tests.support.semantic_loop_native_learning_effect import capability_review
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_two_native_passes_revise_prior_knowledge_without_repreparing_completed_questions(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class NativeLifecycleModel(LifecycleScientificModel):
        def __init__(self):
            super().__init__()
            self.sessions = 0

        def run_learning_pass_with_tools(self, *args, **kwargs):
            self.sessions += 1
            return ScientificModel.run_learning_pass_with_tools(self, *args, **kwargs)

        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            return output.model_copy(update={"capability_review": capability_review(request)})

    model = NativeLifecycleModel()
    seeded = []

    def capture_seed(*args, **kwargs):
        value = _seed_connected_observed_states(*args, **kwargs)
        seeded.append(value)
        return value

    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        side_effect=capture_seed,
    ):
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
        )
    viewer, workflow, projects, store = seeded[0]
    with patch.object(
        loop, "_prepare_native_question", wraps=loop._prepare_native_question
    ) as preparations:
        first = loop.run_pass_with_tools(frontier, request)
        assert first.status == "completed" and first.outcomes[0].disposition == "learned_belief"
        assert preparations.call_count == 1
        first_write = first.outcomes[0].state_write
        assert first_write is not None
        with connection_factory() as connection:
            prior = connection.execute(
                "SELECT entry_version_id,statement FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized'"
            ).fetchall()
        assert len(prior) == 1
        _append_connected_observed_states(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            viewer,
            workflow,
            projects,
            store,
        )
        second_frontier = frontier.model_copy(
            update={"learning_run_id": RunId("learning-work-second-pass")}
        )
        snapshot = PostgresRetrieval(connection_factory).freeze_snapshot(
            tenant, viewer, RunId("learning-work-second-snapshot")
        )
        second_request = request.model_copy(update={"snapshot": snapshot})
        second = loop.run_pass_with_tools(second_frontier, second_request)
        assert second.status == "completed" and second.outcomes[0].disposition == "learned_belief"
        assert preparations.call_count == 2
        assert model.hypothesis_requests[-1].target_entry_version_id == prior[0][0]
        assert model.sessions == 2
        with connection_factory() as connection:
            after = connection.execute(
                "SELECT entry_version_id,statement FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized' ORDER BY entry_version"
            ).fetchall()
        assert len(after) == 2 and prior[0] in after
    fresh_model = NativeLifecycleModel()
    fresh = restart(loop, fresh_model)
    with patch.object(fresh, "_prepare_native_question", side_effect=AssertionError("reprepare")):
        replay = fresh.run_pass_with_tools(second_frontier, second_request)
    assert replay.replayed and replay.outcomes == second.outcomes
    assert fresh_model.sessions == 0
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
