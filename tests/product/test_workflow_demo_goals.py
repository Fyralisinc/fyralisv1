"""Synthetic demo Goals use native declarations and scoped reads, never inference."""

from types import SimpleNamespace

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.product.availability import product_availability
from fyralis.product.goals import ProductGoalService
from tests.retrieval.conftest import principal, register_object
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.workflow_teaching_browser import DEMO_GOALS, NOW, install_demo_goals


def test_demo_goals_are_native_readable_idempotent_and_do_not_enable_inference(
    connection_factory,
    tenant,
):
    p = principal(tenant)
    runtime = compose_runtime(connection_factory, NoSemanticCalls(), clock=FrozenClock(NOW))
    actor = register_object(
        runtime.objects, tenant, "Preparer", "demo-goal-actor", kind=ObjectKind.PERSON
    )
    company = register_object(
        runtime.objects, tenant, "Alpen", "demo-goal-company", kind=ObjectKind.ORGANIZATION
    )
    seed = SimpleNamespace(actor=actor, company=company)
    receipts = install_demo_goals(runtime, p, seed)
    assert len(receipts) == 3
    ids = {r.goal.goal_id for r in receipts}
    assert len(ids) == 3
    assert {r.goal.desired_state for r in receipts} == {text for _, text in DEMO_GOALS}
    replay = install_demo_goals(runtime, p, seed)
    assert {r.goal.goal_id for r in replay} == ids
    assert all(r.replayed for r in replay)

    def counts():
        with connection_factory() as conn:
            return (
                conn.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0],
                conn.execute("SELECT count(*) FROM evidence.items").fetchone()[0],
            )

    before = counts()
    assert install_demo_goals(runtime, p, seed, read_only=True) == ()
    assert counts() == before
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({actor.object_id}),
        product_goal_owner_object_ids=frozenset({actor.object_id}),
    )
    service = ProductGoalService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        connect=connection_factory,
        authorizer=policy.product_goal_authorizer,
    )
    projection = service.company_projection(p, owner_object_ids=frozenset({actor.object_id}))
    assert {g.goal_id for g in projection.goal_index.goals} == ids
    for goal_id in ids:
        view = service.focus(p, goal_id)
        assert view.goal.goal_id == goal_id
        assert view.gap.freshness == "unassessed" and view.latest_next is None
    assert counts() == before
    operations, owners = product_availability(runtime, policy)
    assert operations["goal_create"] and owners[0]["object_id"] == str(actor.object_id)
    assert not operations["assessment_refresh"] and not operations["next_resolve"]
    assert runtime.goal_graphs._authorizer is None

    other = p.model_copy(update={"principal_id": PrincipalId("other-demo-employee")})
    with pytest.raises(PermissionError):
        runtime.goal_graphs.read(other, next(iter(ids)))
    with pytest.raises(PermissionError):
        runtime.goal_declarations.create(
            other,
            CreateGoalRequest(
                command_id="forbidden-demo-goal",
                owner_object_id=actor.object_id,
                desired_state="Unauthorized goal",
            ),
        )
    # The same legitimate native path still works after the rejected reads/writes.
    assert service.focus(p, next(iter(ids))).goal.goal_id in ids
    assert counts() == before
