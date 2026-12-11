"""Home reads notification receipts only for material changes on the requested page."""

import psycopg
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import principal, register_object


def test_home_reads_only_displayed_notifications(
    connection_factory, tenant, monkeypatch, record_property
):
    viewer = principal(tenant)
    model = GoalProvider()
    seed = compose_runtime(connection_factory, model)
    actor = register_object(seed.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    owner = register_object(seed.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    reads = []
    execute = psycopg.Connection.execute

    def observed(connection, query, params=None, **kwargs):
        result = execute(connection, query, params, **kwargs)
        if "SELECT notification_id FROM semantic_runs.product_notification_reads" in str(query):
            requested_ids = tuple(params[2]) if len(params) > 2 else ()
            reads.append((requested_ids, result.rowcount))
        return result

    monkeypatch.setattr(psycopg.Connection, "execute", observed)

    def home(query=b"limit=1"):
        reads.clear()
        status, page = invoke(app, path="/company/home", query=query)
        assert status == 200, page
        return page, list(reads)

    empty, empty_reads = home()
    assert empty["material_changes"] == []
    for command in ("ship", "renew"):
        status, result = invoke(
            app,
            path="/goals",
            method="POST",
            body={
                "command_id": command,
                "owner_object_id": str(owner.object_id),
                "desired_state": f"Complete {command}.",
            },
        )
        assert status == 201, result
    first, _ = home()
    page_query = ("limit=1&cursor=" + first["goal_index"]["next_cursor"]).encode()
    second, initial_reads = home(page_query)
    (change,) = second["material_changes"]
    assert change["unread"]
    for page in (first, second):
        (item,) = page["material_changes"]
        assert invoke(app, path=f"/notifications/{item['change_id']}/read", method="POST")[0] == 200
    before, marked_reads = home(page_query)
    assert before["material_changes"] == [dict(change, unread=False)]
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO semantic_runs.product_notification_reads "
            "(tenant_id, principal_id, notification_id) "
            "SELECT %s,%s,'goal:historical-' || i FROM generate_series(1,256) i",
            (str(tenant), str(viewer.principal_id)),
        )
    after, historical_reads = home(page_query)
    assert after == before
    assert not model.requests
    record_property(
        "notification_receipt_reads",
        {
            "empty": empty_reads,
            "unread": initial_reads,
            "acknowledged": marked_reads,
            "with_history": historical_reads,
        },
    )
    assert empty_reads == []
    assert initial_reads == [((change["change_id"],), 0)]
    assert marked_reads == historical_reads == [((change["change_id"],), 1)]
