"""Product Goal projections exercise the public core boundary without model calls."""

import asyncio
import json
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.retrieval import RetrievalSnapshot
from tests.goals.test_goal_runtime import GoalProvider
from tests.retrieval.conftest import principal, register_object

TOKEN = "product-goal-host-token-0123456789"


@pytest.mark.parametrize("dates", ["missing", "created", "updated", "same", "distinct"])
def test_original_source_dates_survive_http_and_access_restoration(connection_factory, dates):
    from tests.retrieval.conftest import commit_evidence

    tenant = TenantId("source-date-projection")
    viewer = principal(tenant)
    runtime = compose_runtime(connection_factory, GoalProvider())
    owner = register_object(
        runtime.objects, tenant, "Company", "dated-source-company", kind=ObjectKind.ORGANIZATION
    )
    created = None if dates in {"missing", "updated"} else datetime(2026, 6, 9, 12, tzinfo=UTC)
    updated = (
        (created if dates == "same" else datetime(2026, 7, 21, 12, tzinfo=UTC))
        if dates in {"same", "distinct", "updated"}
        else None
    )
    original = commit_evidence(
        runtime.evidence,
        tenant,
        source="dated-ticket",
        item="ticket",
        content="The ticket snapshot reports Done; this is not a completion-event timestamp.",
        source_created_at=created,
        source_updated_at=updated,
    )
    app = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=GoalHostPolicy(
            principal=viewer,
            product_goal_owner_object_ids=frozenset({owner.object_id}),
        ),
    )
    path = f"/evidence/{original.evidence_id}"
    status, body = invoke(app, path=path)
    assert status == 200 and body["content"] == original.candidate.content
    for field, expected in (("source_created_at", created), ("source_updated_at", updated)):
        assert field in body
        assert (datetime.fromisoformat(body[field]) if body[field] else None) == expected
    assert datetime.fromisoformat(body["recorded_at"]) == original.recorded_at
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(original.evidence_id)),
        )
    assert invoke(app, path=path) == (404, {"error": "source_not_found"})
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(original.evidence_id)),
        )
    assert invoke(app, path=path) == (status, body)


def invoke(app, *, path, method="GET", body=None, query=b"", token=TOKEN):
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
                    (b"authorization", ("Bearer " + token).encode()),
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


def test_product_host_lists_and_focuses_explicitly_declared_goals(connection_factory, monkeypatch):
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
    source_status, source = invoke(app, path=f"/evidence/{created['evidence_id']}")
    assert source_status == 200
    assert source["evidence_id"] == created["evidence_id"]
    assert "Atlas is live for enterprise customers" in source["content"]
    assert invoke(app, path=f"/evidence/{created['evidence_id']}", token="wrong") == (
        401,
        {"error": "authentication_required"},
    )
    assert invoke(app, path="/evidence/unknown-evidence") == (
        404,
        {"error": "source_not_found"},
    )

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
    ask_status, ask_attention = invoke(
        app, path="/ask", method="POST", body={"question": "What needs my attention?"}
    )
    assert ask_status == 200, ask_attention
    assert ask_attention["visual_result"]["goal_ids"] == [goal_id]
    assert ask_attention["visual_result"]["goals"] == [
        {"goal_id": goal_id, "title": "Atlas is live for enterprise customers."}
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
    assert atlas_summary["creation_method"] == "externally_declared"
    assert atlas_summary["last_supported_at"] is not None
    assert atlas_summary["source_evidence_ids"] == [created["evidence_id"]]
    assert index["next_cursor"] is None

    def no_overview_state_read(*args, **kwargs):
        raise AssertionError("Card and invalidation reads must not expand State history")

    def no_read_acquisition(*args, **kwargs):
        raise AssertionError("Saved Goal reads must not acquire a new company context")

    def bounded_connect():
        connection = connection_factory()
        connection.execute("SET statement_timeout='500ms'")
        return connection

    with connection_factory() as writer, monkeypatch.context() as patch:
        writer.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"goal-publication:{tenant}",),
        )
        patch.setattr(runtime.goals, "_connect", bounded_connect)
        patch.setattr(runtime.object_states, "load", no_overview_state_read)
        patch.setattr(runtime.retrieval, "_bounded_bootstrap", no_read_acquisition)
        connection_reads = []
        original_connections = runtime.goal_gaps._connection_reader

        def record_connections(principal, selected_goal_id):
            connection_reads.append(selected_goal_id)
            return original_connections(principal, selected_goal_id)

        patch.setattr(runtime.goal_gaps, "_connection_reader", record_connections)
        cards_status, cards = invoke(app, path="/company/cards")
        assert cards_status == 200
        assert cards["goal_index"]["goals"] == index["goals"]
        assert cards["state_changes"] == []
        assert {item["gap"]["freshness"] for item in cards["goal_gaps"]} == {"unassessed"}
        assert connection_reads == []
        event_status, _, event_body = invoke_raw(app, path="/events")
        assert event_status == 200
        token = json.loads(event_body.split("data: ", 1)[1])["publication_sequence"]
        assert isinstance(token, str) and len(token) == 64
        brief_status, brief = invoke(app, path=f"/goals/{goal_id}/focus", query=b"context=brief")
        assert brief_status == 200
        assert brief["trajectory"] is None
        assert brief["goal"]["source_evidence_ids"] == [created["evidence_id"]]
        assert connection_reads == [goal_id, child["goal"]["goal_id"]]
        first_status, first_page = invoke(app, path="/company/cards", query=b"limit=1")
        assert first_status == 200
        next_status, next_page = invoke(
            app,
            path="/company/cards",
            query=urlencode(
                {"limit": 1, "cursor": first_page["goal_index"]["next_cursor"]}
            ).encode(),
        )
        assert next_status == 200
        assert next_page["goal_index"]["next_cursor"] is None
        snapshot = RetrievalSnapshot.model_validate_json(json.dumps(index["snapshot"]))
        current = runtime.goals.load(tenant, viewer, snapshot, goal_ids=(goal_id,))
        history = runtime.goals.history(
            tenant,
            viewer,
            snapshot,
            goal_id=goal_id,
            publication_sequence=index["publication_sequence"],
        )
        assert current.goals[0].version_id == atlas_summary["version_id"]
        assert history[0].version_id == atlas_summary["version_id"]
        exact = runtime.goals.load_versions(
            tenant, viewer, snapshot, (atlas_summary["version_id"],)
        )
        assert exact[0].version_id == atlas_summary["version_id"]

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
    assert {item["reason"] for item in company["attention"]} == {
        "Current Gap has not been assessed."
    }
    assert {item["source"] for item in company["attention"]} == {"fyralis"}
    assert len(company["material_changes"]) == 2
    assert company["state_changes"] == []
    assert {item["goal_id"] for item in company["goal_gaps"]} == {
        goal_id,
        child["goal"]["goal_id"],
    }
    assert {item["gap"]["freshness"] for item in company["goal_gaps"]} == {"unassessed"}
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
    pin_status, pin = invoke(
        app,
        path=f"/goals/{goal_id}/home-preference",
        method="PUT",
        body={"goal_id": goal_id, "pinned": True},
    )
    assert pin_status == 200
    assert pin == {"goal_id": goal_id, "pinned": True}
    pinned_home = invoke(app, path="/company/home")[1]
    assert next(item for item in pinned_home["attention"] if item["goal_id"] == goal_id) == {
        "goal_id": goal_id,
        "source": "pinned",
        "reason": "Pinned by you.",
    }
    assert invoke(
        app,
        path=f"/goals/{goal_id}/home-preference",
        method="PUT",
        body={"goal_id": goal_id, "pinned": False},
    ) == (200, {"goal_id": goal_id, "pinned": False})
    assert invoke(
        app,
        path="/goals/forged/home-preference",
        method="PUT",
        body={"goal_id": "forged", "pinned": True},
    ) == (403, {"error": "goal_read_denied"})
    event_status, event_headers, event_body = invoke_raw(app, path="/events")
    assert event_status == 200
    assert event_headers["content-type"] == "text/event-stream"
    assert "event: invalidate" in event_body
    assert "publication_sequence" in event_body

    status, focus = invoke(app, path=f"/goals/{goal_id}/focus")
    assert status == 200
    assert focus["goal"]["goal_id"] == goal_id
    assert focus["gap"]["freshness"] == "unassessed"
    assert focus["latest_next"] is None
    assert focus["decision_updates"][0]["decision_id"] == "atlas-release"
    assert focus["decision_updates"][0]["chosen_option_id"] == "approve"
    assert focus["decision_updates"][0]["evidence_id"]
    assert len(focus["workstreams"]) == 1
    assert focus["workstreams"][0]["workstream_id"] == "goal-work:" + child["goal"]["goal_id"]
    assert focus["workstreams"][0]["title"] == child["goal"]["desired_state"]
    assert focus["execution_coverage"] == []
    assert focus["trajectory"]["baseline_status"] == "unavailable"
    assert focus["trajectory"]["start_states"] == []
    assert focus["trajectory"]["current_states"] == []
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
