import asyncio
import json

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from tests.goals.test_goal_runtime import GoalProvider
from tests.retrieval.conftest import principal, register_object

SECRET = "browser-product-e2e-secret-0123456789"
ORIGIN = "http://127.0.0.1:5173"


def invoke(app, *, method, path, headers=(), body=None):
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "method": method,
                "path": path,
                "query_string": b"",
                "headers": list(headers),
            },
            receive,
            send,
        )
    )
    response_headers = {key.decode(): value.decode() for key, value in sent[0]["headers"]}
    response_body = sent[1].get("body", b"")
    return sent[0]["status"], response_headers, response_body


def test_browser_product_flow_uses_cookie_csrf_and_real_product_projections(
    connection_factory, monkeypatch
):
    tenant = TenantId("browser-product-e2e")
    viewer = principal(tenant)
    provider = GoalProvider()
    seed = compose_runtime(connection_factory, provider)
    actor = register_object(seed.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    owner = register_object(seed.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    project = register_object(seed.objects, tenant, "Atlas", "project", kind=ObjectKind.PROJECT)
    policy = GoalHostPolicy(
        principal=viewer,
        company_name="Rook Systems",
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        graph_owner_object_ids=frozenset({owner.object_id}),
        authority_binding_owner_object_ids=frozenset({owner.object_id}),
        decision_owner_object_ids=frozenset({owner.object_id}),
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    runtime = compose_runtime(
        connection_factory,
        provider,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_authorizer=policy.graph_authorizer,
        authority_binding_authorizer=policy.authority_binding_authorizer,
        decision_authorizer=policy.decision_authorizer,
    )
    app = ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(SECRET),
        policy=policy,
        origin=ORIGIN,
        secure_cookie=False,
    )

    bootstrap_status, bootstrap_headers, bootstrap_body = invoke(
        app,
        method="POST",
        path="/session",
        headers=(
            (b"origin", ORIGIN.encode()),
            (b"authorization", ("Bearer " + SECRET).encode()),
        ),
    )
    assert bootstrap_status == 201
    session = json.loads(bootstrap_body)
    cookie = bootstrap_headers["set-cookie"].split(";", 1)[0]
    authorized_headers = (
        (b"cookie", cookie.encode()),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )

    create_status, _, create_body = invoke(
        app,
        method="POST",
        path="/goals",
        headers=authorized_headers,
        body={
            "command_id": "declare-atlas-browser-e2e",
            "owner_object_id": str(owner.object_id),
            "desired_state": "Atlas is live for enterprise customers.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    assert create_status == 201
    created = json.loads(create_body)

    # Ask navigation/actions need the authorized Goal and assessment, not broad State history.
    from fyralis.product.goals import ProductGoalService

    def no_trajectory(*args, **kwargs):
        raise AssertionError("Ask must not load the full Object-State trajectory")

    monkeypatch.setattr(ProductGoalService, "_trajectory", no_trajectory)
    for mode, extra in (
        ("navigate", {}),
        ("action", {"action": {"type": "set_goal_pin", "pinned": True}}),
    ):
        ask_status, _, ask_body = invoke(
            app,
            method="POST",
            path="/ask",
            headers=authorized_headers,
            body={
                "question": "Focus this Goal",
                "goal_id": created["goal"]["goal_id"],
                "mode": mode,
                **extra,
            },
        )
        assert ask_status == 200, ask_body
        assert json.loads(ask_body)["mode"] == mode

    home_status, _, home_body = invoke(
        app,
        method="GET",
        path="/company/home",
        headers=((b"cookie", cookie.encode()),),
    )
    assert home_status == 200
    home = json.loads(home_body)
    assert home["company_name"] == "Rook Systems"
    assert [goal["goal_id"] for goal in home["goal_index"]["goals"]] == [created["goal"]["goal_id"]]

    event_status, event_headers, event_body = invoke(
        app,
        method="GET",
        path="/events",
        headers=((b"cookie", cookie.encode()),),
    )
    assert event_status == 200
    assert event_headers["content-type"] == "text/event-stream"
    assert b"event: invalidate" in event_body

    notification_id = home["material_changes"][0]["change_id"]
    assert (
        invoke(
            app,
            method="POST",
            path=f"/notifications/{notification_id}/read",
            headers=((b"cookie", cookie.encode()),),
        )[0]
        == 403
    )
    assert (
        invoke(
            app,
            method="POST",
            path=f"/notifications/{notification_id}/read",
            headers=authorized_headers,
        )[0]
        == 200
    )

    assert (
        invoke(
            app,
            method="DELETE",
            path="/session",
            headers=authorized_headers,
        )[0]
        == 200
    )
    assert (
        invoke(
            app,
            method="GET",
            path="/company/home",
            headers=((b"cookie", cookie.encode()),),
        )[0]
        == 401
    )
    assert not provider.requests
