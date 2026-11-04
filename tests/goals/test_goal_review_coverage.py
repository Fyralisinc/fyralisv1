from fyralis.app.goal_review import GoalReviewService
from fyralis.app.goal_review_material import GoalReviewMaterial
from fyralis.foundation import RunId
from tests.goals.test_goal_review_service import ReviewModel
from tests.goals.test_goal_store import scenario as scenario


def publish(scenario, ids):
    tenant, viewer, _, _, store, run, op, *_ = scenario
    sequence = 0
    for start in range(0, len(ids), 16):
        name = "review-population-" + str(start)
        run(name)
        receipt = store.apply(
            tenant,
            RunId(name),
            viewer,
            tuple(
                op(goal_id=identifier, ordinal=i + 1, desired_state=label)
                for i, (identifier, label) in enumerate(ids[start : start + 16])
            ),
            expected_publication_sequence=sequence,
        )
        sequence = receipt.versions[-1].publication_sequence


def test_two_anchors_never_expand_beyond_eight_candidates(scenario, connection_factory):
    publish(
        scenario,
        [
            (f"goal-{i:03}", "Zebra market launch" if i in {1, 9} else "Atlas export readiness")
            for i in range(10)
        ],
    )
    material = GoalReviewMaterial(connection_factory, scenario[1], authorizer=lambda p, g: True)
    material.prepare()
    assert len(material.data["goals"]) == 8
    assert material.data["after_goal_id"] == "goal-001"
    assert material.data["has_more"]
    ids = [g["goal_id"] for g in material.data["goals"].values()]
    assert ids[:2] == ["goal-000", "goal-001"]
    assert len(material.packet()["goals"]) == 8


def test_inaccessible_prefix_advances_without_model_work_and_later_goal_is_reviewed(
    scenario, connection_factory
):
    publish(scenario, [(f"goal-{i:03}", "Atlas export readiness") for i in range(129)])
    model = ReviewModel()
    service = GoalReviewService(
        connection_factory, model=model, authorizer=lambda p, g: g.goal_id == "goal-128"
    )
    first = service.run_once(scenario[1])
    assert first["status"] == "completed" and model.calls == 0
    assert first["result"] == {"pairs": [], "connections": []}
    second = service.run_once(scenario[1])
    assert second["status"] == "completed" and model.calls == 1
    assert service.connections(scenario[1], "goal-128")
    assert service.run_once(scenario[1])["status"] == "not_due"
