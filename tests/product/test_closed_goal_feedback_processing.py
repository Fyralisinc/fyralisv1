"""Accepted factual feedback remains processable after the related Goal closes."""

from fyralis.app import compose_runtime
from fyralis.app.decisions import DecisionCommitRequest
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.providers import ScriptedProvider
from tests.goals.test_goal_store import scenario as scenario
from tests.product.test_feedback_boundaries import decision_context
from tests.product.test_founder_feedback_loop import FeedbackIdentityModel
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG


def test_committed_source_is_processed_after_goal_closure_without_reopening(
    scenario,
    connection_factory,
):
    service, viewer, actor, _ = decision_context(scenario, connection_factory)
    service.commit(
        viewer,
        "atlas-approval",
        DecisionCommitRequest(
            command_id="choose-before-close", expected_version=1, chosen_option_id="approve"
        ),
        actor_object_id=actor.object_id,
    )
    original_source = service.committed_updates_for_goal(viewer, "atlas")[0]["evidence_id"]
    tenant, _, sources, _, goals, start, op, _, _, _ = scenario
    start("close-after-feedback", 2)
    closed = goals.apply(
        tenant,
        RunId("close-after-feedback"),
        viewer,
        (
            op(
                goal_id="atlas",
                operation="close",
                expected_version=1,
                status="closed",
                close_reason="achieved",
                operation_evidence_ids=(sources[2].evidence_id,),
                supporting_evidence_ids=(sources[0].evidence_id, sources[2].evidence_id),
                inherit_prior_support=True,
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]
    assert closed.status == "closed"
    model = FeedbackIdentityModel()
    runtime = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
    )
    maintenance = GoalFeedbackMaintenance(
        runtime,
        SharedIdentityBatchRunner(runtime, model, CONFIG),
        owner_object_ids=frozenset({closed.owner_object_id}),
        authorizer=lambda p, g: True,
    )
    processed = maintenance.run_once(viewer, goal_ids=("atlas",))
    assert processed.status == "completed", processed
    assert processed.evidence_ids == (original_source,)
    batch = runtime.assimilation_batches.get_batch(tenant, processed.batch_ids[0])
    assert batch.terminal_outcome.object_state_receipt is not None
    assert batch.terminal_outcome.goal_receipt is None
    snapshot = runtime.retrieval.freeze_snapshot(tenant, viewer, RunId("closed-feedback-read"))
    assert runtime.goals.load(tenant, viewer, snapshot, goal_ids=("atlas",)).goals == (closed,)
    assert maintenance.run_once(viewer, goal_ids=("atlas",)).status == "idle"
    assert model.calls == 1
