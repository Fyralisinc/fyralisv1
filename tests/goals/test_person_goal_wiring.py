"""Actual composed worker and protected product read consume saved canonical relevance."""

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers import ScriptedProvider
from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_person_goal_service import setup_service
from tests.product.test_browser_session import invoke


def test_configured_existing_worker_publishes_person_links_and_product_reads_without_inference(
    scenario, connection_factory
):
    _, viewer, _, _, _, _, _, _, _, _ = scenario
    _, model, _, original, founder, source = setup_service(scenario, connection_factory)
    owners = frozenset({original.owner_object_id})

    def read(p, g):
        return p == viewer and g.owner_object_id in owners

    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        person_goal_model=model,
        person_goal_actor_object_id=founder.object_id,
        person_goal_owner_object_ids=owners,
        person_goal_authorizer=lambda p, o: p == viewer and o == founder.object_id,
        goal_gap_reader_authorizer=read,
        goal_gap_worker_authorizer=lambda p: p == viewer,
    )
    worked = application.goal_gap_worker.run_once(viewer, max_refreshes=1)
    assert worked.person_goal_review["status"] == "completed"
    assert application.goal_gap_worker.run_once(viewer).person_goal_review["status"] == "idle"
    policy = GoalHostPolicy(
        principal=viewer, actor_object_id=founder.object_id, product_goal_owner_object_ids=owners
    )
    secret = "person-goal-wiring-secret-0123456789"
    product = ProductGoalBrowserHttpApp(
        application,
        bearer_secret=SecretStr(secret),
        policy=policy,
        origin="https://fyralis.example",
    )
    path = "/company/personal-goals"
    assert invoke(product, "GET", path)[0] == 401
    login = invoke(
        product,
        "POST",
        "/session",
        (
            (b"origin", b"https://fyralis.example"),
            (b"authorization", f"Bearer {secret}".encode()),
        ),
    )
    cookie = login[1]["set-cookie"].split(";", 1)[0].encode()
    response = invoke(product, "GET", path, ((b"cookie", cookie),))
    assert response[0] == 200
    saved = response[2]["view"]["cards"][0]
    assert saved["person_id"] == founder.object_id
    assert saved["goal_id"] == original.goal_id
    assert saved["relationship_support"][0]["evidence_id"] == source.evidence_id
    assert saved["priority"] == "now"
    assert saved["status"] == "unknown"
    assert saved["next_move"]
    assert invoke(product, "POST", path, ((b"cookie", cookie),))[0] in {403, 405}
    assert model.calls == 1
