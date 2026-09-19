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


def invoke_raw(app, *, path, method="GET"):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": path,
                "method": method,
                "query_string": b"",
                "headers": [(b"authorization", ("Bearer " + TOKEN).encode())],
            },
            receive,
            send,
        )
    )
    headers = {key.decode(): value.decode() for key, value in sent[0]["headers"]}
    return sent[0]["status"], headers, sent[1]["body"].decode()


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

    decision_status, decision = invoke(
        app,
        path=f"/goals/{goal_id}/decisions/atlas-release",
        method="PUT",
        body={
            "command_id": "request-atlas-release",
            "expected_version": 0,
            "decision": {
                "decision_id": "atlas-release",
                "question": "Should Atlas ship under the approved exception?",
                "blocking_reason": "The release cannot proceed without approval.",
                "authority_binding_id": "atlas-approval",
                "required_scope": "approval",
                "related_goal_ids": [goal_id],
                "options": [
                    {"option_id": "approve", "description": "Approve release."},
                    {"option_id": "decline", "description": "Decline release."},
                ],
                "basis_evidence_ids": [created["evidence_id"]],
            },
        },
    )
    assert decision_status == 200
    assert decision["version"] == 1
    assert invoke(app, path="/decisions/atlas-release") == (200, decision)
    waiting_status, waiting = invoke(app, path="/waiting-on-you")
    assert waiting_status == 200
    assert [item["item_id"] for item in waiting["items"]] == ["atlas-release"]
    authority_body = {
        "binding_id": "atlas-approval",
        "subject_object_id": str(actor.object_id),
        "scope": "approval",
        "target_goal_ids": [goal_id],
        "rationale": "Alex is the recorded approver.",
        "basis_evidence_ids": [created["evidence_id"]],
    }
    revoked_status, revoked = invoke(
        app,
        path=f"/goals/{goal_id}/authority/atlas-approval",
        method="PUT",
        body={
            "command_id": "revoke-alex",
            "expected_version": 1,
            "binding": {**authority_body, "status": "revoked"},
        },
    )
    assert revoked_status == 200 and revoked["version"] == 2
    assert invoke(app, path="/waiting-on-you") == (200, {"items": []})
    restored_status, restored = invoke(
        app,
        path=f"/goals/{goal_id}/authority/atlas-approval",
        method="PUT",
        body={
            "command_id": "restore-alex",
            "expected_version": 2,
            "binding": authority_body,
        },
    )
    assert restored_status == 200 and restored["version"] == 3
    assert [item["item_id"] for item in invoke(app, path="/waiting-on-you")[1]["items"]] == [
        "atlas-release"
    ]
    commit_status, committed = invoke(
        app,
        path="/decisions/atlas-release/commit",
        method="POST",
        body={
            "command_id": "approve-atlas-release",
            "expected_version": 1,
            "chosen_option_id": "approve",
        },
    )
    assert commit_status == 200
    assert committed["version"] == 2
    assert committed["status"] == "committed"
    assert invoke(app, path="/waiting-on-you") == (200, {"items": []})
    replay_status, replayed_commit = invoke(
        app,
        path="/decisions/atlas-release/commit",
        method="POST",
        body={
            "command_id": "approve-atlas-release",
            "expected_version": 99,
            "chosen_option_id": "approve",
        },
    )
    assert replay_status == 200
    assert replayed_commit == committed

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
    assert [item["relation_id"] for item in company["graph"]["relations"]] == [
        "atlas-needs-security"
    ]
    assert [item["route_id"] for item in company["graph"]["routes"]] == ["atlas-security-route"]
    assert company["company_name"] == "Rook Systems"
    assert {item["reason"] for item in company["attention"]} == {"unassessed"}
    assert len(company["material_changes"]) == 2
    assert all(item["unread"] for item in company["material_changes"])
    notification_id = company["material_changes"][0]["change_id"]
    assert invoke(app, path="/notifications/goal:forged-version/read", method="POST") == (
        400,
        {"error": "invalid_goal_read"},
    )
    assert invoke(app, path=f"/notifications/{notification_id}/read", method="POST") == (
        200,
        {"notification_id": notification_id, "unread": False},
    )
    refreshed = invoke(app, path="/company/home")[1]
    assert (
        next(
            item for item in refreshed["material_changes"] if item["change_id"] == notification_id
        )["unread"]
        is False
    )
    home_status, home = invoke(app, path="/company/home")
    assert home_status == 200
    assert home["company_name"] == company["company_name"]
    assert home["attention"] == company["attention"]
    assert home["graph"] == company["graph"]
    event_status, event_headers, event_body = invoke_raw(app, path="/events")
    assert event_status == 200
    assert event_headers["content-type"] == "text/event-stream"
    assert "event: invalidate" in event_body
    assert "publication_sequence" in event_body

    status, focus = invoke(app, path=f"/goals/{goal_id}/focus")
    assert status == 200
    assert focus["goal"]["goal_id"] == goal_id
    assert focus["gap"]["freshness"] == "unassessed"
    assert [item["version_id"] for item in focus["history"]] == [focus["goal"]["version_id"]]
    assert [item["relation_id"] for item in focus["graph"]["relations"]] == ["atlas-needs-security"]
    assert [item["route_id"] for item in focus["graph"]["routes"]] == ["atlas-security-route"]
    child_focus_status, child_focus = invoke(app, path=f"/goals/{child['goal']['goal_id']}/focus")
    assert child_focus_status == 200
    assert [item["route_id"] for item in child_focus["graph"]["routes"]] == ["atlas-security-route"]

    for ordinal in range(19):
        assert (
            invoke(
                app,
                path="/goals",
                method="POST",
                body={
                    "command_id": f"declare-pagination-{ordinal}",
                    "owner_object_id": str(owner.object_id),
                    "desired_state": f"Pagination Goal {ordinal} is complete.",
                    "grounded_object_ids": [str(project.object_id)],
                },
            )[0]
            == 201
        )
    first_page = invoke(app, path="/company/home", query=b"limit=20")[1]
    assert len(first_page["goal_index"]["goals"]) == 20
    assert first_page["goal_index"]["next_cursor"] is not None
    second_status, second_page = invoke(
        app,
        path="/company/home",
        query=("limit=20&cursor=" + first_page["goal_index"]["next_cursor"]).encode(),
    )
    assert second_status == 200, (first_page["goal_index"]["next_cursor"], second_page)
    assert len(second_page["goal_index"]["goals"]) == 1
    second_page_notification = second_page["material_changes"][0]["change_id"]
    assert (
        invoke(
            app,
            path=f"/notifications/{second_page_notification}/read",
            method="POST",
        )[0]
        == 200
    )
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
    decision_status, decision_body = invoke(
        app,
        path="/goals/goal-one/decisions/forged-decision",
        method="PUT",
        body={},
    )
    assert decision_status == 403
    assert decision_body == {"error": "decision_denied"}
    scenario_status, scenario_body = invoke(
        app,
        path="/scenarios",
        method="POST",
        body={
            "command_id": "forged-scenario",
            "expected_version": 0,
            "scenario_id": "forged-scenario",
            "title": "Forged Scenario",
            "description": "This host has no Scenario grant.",
            "route_changes": [
                {
                    "expected_version": 0,
                    "route": {
                        "route_id": "forged-route",
                        "parent_goal_id": "goal-one",
                        "description": "Forged route.",
                        "rationale": "No grant exists.",
                        "status": "active",
                    },
                }
            ],
        },
    )
    assert scenario_status == 403
    assert scenario_body == {"error": "scenario_denied"}
    delegation_status, delegation_body = invoke(
        app,
        path="/delegations",
        method="POST",
        body={
            "command_id": "forged-delegation",
            "expected_version": 0,
            "delegation_id": "forged-delegation",
            "parent_binding_id": "forged-approval",
            "delegate_object_id": "forged-person",
            "scope": "approval",
            "target_goal_ids": ["goal-one"],
            "rationale": "This host has no Delegation grant.",
        },
    )
    assert delegation_status == 403
    assert delegation_body == {"error": "delegation_denied"}
    assert not provider.requests
