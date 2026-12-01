import pytest

from fyralis.answering import GoalNextConflict
from fyralis.semantic_loop import GoalNextAction, GoalNextAnswer
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from tests.execution.test_capability_execution import build_binding
from tests.execution.test_runner import frame
from tests.goals.test_goal_next_core import resolve_next


def test_current_goal_next_launch_replays_into_same_native_work_and_executes(
    connection_factory, instant
):
    from types import SimpleNamespace

    from fyralis.answering import PostgresGoalGapStore
    from fyralis.app import compose_runtime
    from fyralis.app.goal_gaps import GoalGapService
    from fyralis.app.goal_next import GoalNextService
    from fyralis.foundation import TenantId
    from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
    from tests.goals.test_goal_next_core import NextCoreModel
    from tests.retrieval.conftest import principal
    from tests.support.goal_work_loop import seed_published_inquiry

    tenant = TenantId("gap-core-" + CASES[0].name)
    _, cap_viewer, execution, definition, work, state = build_binding(
        connection_factory, tenant, instant
    )
    model = NextCoreModel()
    app = compose_runtime(connection_factory, model, assimilation_batch_size=20)
    seeded, _, _ = seed_gap_case(app, CASES[0])
    viewer = principal(tenant)
    store = PostgresGoalGapStore(connection_factory)
    gap = GoalGapService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    goal = gap.get(viewer, seeded.goal_id).goal
    seed_published_inquiry(SimpleNamespace(goal_gaps=gap), viewer, goal, model)
    next_service = GoalNextService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        gaps=gap,
        gap_store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    next_core = (app, model, viewer, goal, gap, next_service)
    assert cap_viewer == viewer
    ref = GoalNextExecutionRef(capability=definition.capability, binding_version=definition.version)
    next_service._execution_options = lambda p, g: (ref,)
    statement = "Read the permitted finding for this fixture."

    def recommend(request, source, proposal):
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextAction(
                execution=ref,
                no_expectation_reason="This fixture qualifies operational execution only.",
                statement=statement,
                intended_effect="Acquire the permitted operational result.",
                rationale="The installed route is available.",
                constraints="Only the fixture resource.",
                subject_handles=(),
                state_entry_version_ids=(),
                capability_entry_version_ids=(),
                basis_evidence=(source.handle,),
            ),
        )

    model.recommendation = recommend
    first, _ = resolve_next(next_core)
    prior = work.authorize_input

    def authorize_input(p, item):
        if item.kind == "goal":
            current = next_service.read(p, item.reference, first.run_id)
            return current.freshness == "current" and current.goal_version_id == item.version
        return prior(p, item)

    work.authorize_input = authorize_input
    req = frame(
        command_id="goal-work",
        outcome=statement,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        goal_next_run_id=first.run_id,
        capability_id=ref.capability.capability_id,
        capability_version=ref.capability.version,
        execution_binding_version=1,
    ).request
    with pytest.raises(GoalNextConflict):
        next_service.launch_work(
            viewer, goal.goal_id, first.run_id, req, proposal_digest="wrong", execution=execution
        )
    accepted = next_service.launch_work(
        viewer,
        goal.goal_id,
        first.run_id,
        req,
        proposal_digest=first.proposal_digest,
        execution=execution,
    )
    assert (
        next_service.launch_work(
            viewer,
            goal.goal_id,
            first.run_id,
            req,
            proposal_digest=first.proposal_digest,
            execution=execution,
        )
        == accepted
    )
    assert {item.kind for item in accepted.inputs} == {"goal", "capability"}
    executed = work.tick(viewer, req.command_id)
    assert executed.results[0].status == "completed" and len(state["calls"]) == 1
    assert executed.request.goal_next_run_id == first.run_id
