"""Product Goal projections exercise the public core boundary without model calls."""

import asyncio
import json

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from tests.goals.test_goal_runtime import GoalProvider
from tests.retrieval.conftest import principal, register_object

TOKEN = "product-goal-host-token-0123456789"


def invoke(app, *, path, method="GET", body=None, query=b""):
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": path,
                "method": method,
                "query_string": query,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"authorization", ("Bearer " + TOKEN).encode()),
                ],
            },
            receive,
            send,
        )
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_product_host_lists_and_focuses_explicitly_declared_goals(connection_factory):
    tenant = TenantId("product-goal-projection")
    viewer = principal(tenant)
    provider = GoalProvider()
    seed = compose_runtime(connection_factory, provider)
    actor = register_object(seed.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    owner = register_object(seed.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    project = register_object(seed.objects, tenant, "Atlas", "project", kind=ObjectKind.PROJECT)
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        graph_owner_object_ids=frozenset({owner.object_id}),
        authority_binding_owner_object_ids=frozenset({owner.object_id}),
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
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)

    created_status, created = invoke(
        app,
        path="/goals",
        method="POST",
        body={
            "command_id": "declare-atlas",
            "owner_object_id": str(owner.object_id),
            "desired_state": "Atlas is live for enterprise customers.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    assert created_status == 201
    goal_id = created["goal"]["goal_id"]

    child_status, child = invoke(
        app,
        path="/goals",
        method="POST",
        body={
            "command_id": "declare-security",
            "owner_object_id": str(owner.object_id),
            "desired_state": "Atlas has completed its enterprise security review.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    assert child_status == 201
    relation_status, relation = invoke(
        app,
        path=f"/goals/{goal_id}/relations/atlas-needs-security",
        method="PUT",
        body={
            "command_id": "connect-atlas-security",
            "expected_version": 0,
            "relation": {
                "relation_id": "atlas-needs-security",
                "parent_goal_id": goal_id,
                "child_goal_id": child["goal"]["goal_id"],
                "relation_type": "required_for",
                "rationale": "Security review must finish before enterprise launch.",
            },
        },
    )
    assert relation_status == 200
    assert relation["version"] == 1
    route_status, route = invoke(
        app,
        path=f"/goals/{goal_id}/routes/atlas-security-route",
        method="PUT",
        body={
            "command_id": "choose-atlas-route",
            "expected_version": 0,
            "route": {
                "route_id": "atlas-security-route",
                "parent_goal_id": goal_id,
                "description": "Complete security review before the enterprise launch.",
                "rationale": "This is the currently selected delivery route.",
                "status": "active",
                "requirement_goal_ids": [child["goal"]["goal_id"]],
            },
        },
    )
    assert route_status == 200
    assert route["version"] == 1

    authority_status, authority = invoke(
        app,
        path=f"/goals/{goal_id}/authority/atlas-approval",
        method="PUT",
        body={
            "command_id": "authorize-alex",
            "expected_version": 0,
            "binding": {
                "binding_id": "atlas-approval",
                "subject_object_id": str(actor.object_id),
                "scope": "approval",
                "target_goal_ids": [goal_id],
                "rationale": "Alex is the recorded approver.",
                "basis_evidence_ids": [created["evidence_id"]],
            },
        },
    )
    assert authority_status == 200
    assert authority["version"] == 1

    status, index = invoke(app, path="/goals")
    assert status == 200
    assert {item["goal_id"] for item in index["goals"]} == {
        goal_id,
        child["goal"]["goal_id"],
    }
    atlas_summary = next(item for item in index["goals"] if item["goal_id"] == goal_id)
    assert atlas_summary["desired_state"] == "Atlas is live for enterprise customers."
    assert index["next_cursor"] is None

    queue_status, queue = invoke(app, path="/company/review-queue")
    assert queue_status == 200
    assert {item["goal"]["goal_id"] for item in queue["items"]} == {
        goal_id,
        child["goal"]["goal_id"],
    }
    assert {item["gap"]["freshness"] for item in queue["items"]} == {"unassessed"}

    company_status, company = invoke(app, path="/company/projection")
    assert company_status == 200
    assert company["goal_index"]["goals"] == index["goals"]
    assert company["review_queue"]["items"] == queue["items"]

    status, focus = invoke(app, path=f"/goals/{goal_id}/focus")
    assert status == 200
    assert focus["goal"]["goal_id"] == goal_id
    assert focus["gap"]["freshness"] == "unassessed"
    assert [item["version_id"] for item in focus["history"]] == [focus["goal"]["version_id"]]
    assert [item["relation_id"] for item in focus["graph"]["relations"]] == [
        "atlas-needs-security"
    ]
    assert [item["route_id"] for item in focus["graph"]["routes"]] == [
        "atlas-security-route"
    ]
    child_focus_status, child_focus = invoke(
        app, path=f"/goals/{child['goal']['goal_id']}/focus"
    )
    assert child_focus_status == 200
    assert [item["route_id"] for item in child_focus["graph"]["routes"]] == [
        "atlas-security-route"
    ]
    assert not provider.requests


def test_product_goal_index_requires_explicit_server_scope(connection_factory):
    tenant = TenantId("product-goal-denied")
    viewer = principal(tenant)
    provider = GoalProvider()
    runtime = compose_runtime(connection_factory, provider)
    app = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=GoalHostPolicy(principal=viewer),
    )

    status, body = invoke(app, path="/goals")
    assert status == 403
    assert body == {"error": "goal_read_denied"}
    graph_status, graph_body = invoke(
        app,
        path="/goals/goal-one/relations/goal-one-needs-goal-two",
        method="PUT",
        body={
            "command_id": "forged-graph-write",
            "expected_version": 0,
            "relation": {
                "relation_id": "goal-one-needs-goal-two",
                "parent_goal_id": "goal-one",
                "child_goal_id": "goal-two",
                "relation_type": "required_for",
                "rationale": "This host has no graph grant.",
            },
        },
    )
    assert graph_status == 403
    assert graph_body == {"error": "goal_graph_denied"}
    authority_status, authority_body = invoke(
        app,
        path="/goals/goal-one/authority/forged-approval",
        method="PUT",
        body={
            "command_id": "forged-authority-write",
            "expected_version": 0,
            "binding": {
                "binding_id": "forged-approval",
                "subject_object_id": "forged-person",
                "scope": "approval",
                "target_goal_ids": ["goal-one"],
                "rationale": "This host has no authority grant.",
                "basis_evidence_ids": ["forged-evidence"],
            },
        },
    )
    assert authority_status == 403
    assert authority_body == {"error": "authority_binding_denied"}
    assert not provider.requests
