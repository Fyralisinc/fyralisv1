"""Product proof for isolated Scenarios and accepted bounded Delegations."""

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.retrieval import PostgresRetrieval
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import principal, register_object


def test_scenario_acceptance_and_delegated_decision_flow(connection_factory, monkeypatch):
    tenant = TenantId("product-scenarios-delegations")
    viewer = principal(tenant)
    provider = GoalProvider()
    seed = compose_runtime(connection_factory, provider)
    alex = register_object(seed.objects, tenant, "Alex", "actor-alex", kind=ObjectKind.PERSON)
    priya = register_object(seed.objects, tenant, "Priya", "actor-priya", kind=ObjectKind.PERSON)
    owner = register_object(seed.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    project = register_object(seed.objects, tenant, "Atlas", "project", kind=ObjectKind.PROJECT)
    owners = frozenset({owner.object_id})
    alex_policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=alex.object_id,
        declaration_owner_object_ids=owners,
        graph_owner_object_ids=owners,
        authority_binding_owner_object_ids=owners,
        decision_owner_object_ids=owners,
        delegation_owner_object_ids=owners,
        scenario_owner_object_ids=owners,
        product_goal_owner_object_ids=owners,
    )
    runtime = compose_runtime(
        connection_factory,
        provider,
        goal_declaration_authorizer=alex_policy.declaration_authorizer,
        goal_gap_reader_authorizer=alex_policy.product_goal_authorizer,
        goal_graph_reader_authorizer=alex_policy.product_goal_authorizer,
        goal_graph_authorizer=alex_policy.graph_authorizer,
        authority_binding_authorizer=alex_policy.authority_binding_authorizer,
        decision_authorizer=alex_policy.decision_authorizer,
        delegation_authorizer=alex_policy.delegation_authorizer,
        scenario_authorizer=alex_policy.scenario_authorizer,
    )
    original_bootstrap = PostgresRetrieval.bootstrap

    def bootstrap(self, tenant_id, principal, request, **kwargs):
        assert not request.scope_id.startswith(("scenario:", "delegation:", "authority-binding:"))
        return original_bootstrap(self, tenant_id, principal, request, **kwargs)

    monkeypatch.setattr(PostgresRetrieval, "bootstrap", bootstrap)

    alex_app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=alex_policy)
    priya_policy = alex_policy.model_copy(update={"actor_object_id": priya.object_id})
    priya_app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=priya_policy)

    _, parent = invoke(
        alex_app,
        path="/goals",
        method="POST",
        body={
            "command_id": "declare-atlas",
            "owner_object_id": str(owner.object_id),
            "desired_state": "Atlas is live for enterprise customers.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    _, requirement = invoke(
        alex_app,
        path="/goals",
        method="POST",
        body={
            "command_id": "declare-security",
            "owner_object_id": str(owner.object_id),
            "desired_state": "Atlas security review is complete.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    _, outside = invoke(
        alex_app,
        path="/goals",
        method="POST",
        body={
            "command_id": "declare-outside",
            "owner_object_id": str(owner.object_id),
            "desired_state": "An unrelated operating goal is complete.",
            "grounded_object_ids": [str(project.object_id)],
        },
    )
    parent_id = parent["goal"]["goal_id"]
    requirement_id = requirement["goal"]["goal_id"]
    outside_id = outside["goal"]["goal_id"]
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/routes/atlas-route",
            method="PUT",
            body={
                "command_id": "initial-route",
                "expected_version": 0,
                "route": {
                    "route_id": "atlas-route",
                    "parent_goal_id": parent_id,
                    "description": "Complete the standard security review.",
                    "rationale": "The standard review is the current plan.",
                    "status": "active",
                    "requirement_goal_ids": [requirement_id],
                },
            },
        )[0]
        == 200
    )

    scenario_body = {
        "command_id": "draft-expedited-route",
        "expected_version": 0,
        "scenario_id": "expedited-atlas",
        "title": "Expedited Atlas launch",
        "description": "Explore an expedited security route without changing the live plan.",
        "route_changes": [
            {
                "expected_version": 1,
                "route": {
                    "route_id": "atlas-route",
                    "parent_goal_id": parent_id,
                    "description": "Use the expedited security review.",
                    "rationale": "This route shortens the launch path.",
                    "status": "active",
                    "requirement_goal_ids": [requirement_id],
                },
            }
        ],
    }
    draft_status, draft = invoke(alex_app, path="/scenarios", method="POST", body=scenario_body)
    assert draft_status == 200 and draft["status"] == "draft" and draft["version"] == 1
    assert draft["allowed_actions"] == ["accept", "reject"]
    assert draft["target_goals"] == [
        {"goal_id": parent_id, "title": parent["goal"]["desired_state"]},
        {"goal_id": requirement_id, "title": requirement["goal"]["desired_state"]},
    ]
    assert invoke(priya_app, path="/scenarios/expedited-atlas")[1]["allowed_actions"] == []
    denied_update = {
        **scenario_body,
        "command_id": "priya-edits-alex-scenario",
        "expected_version": 1,
    }
    assert invoke(priya_app, path="/scenarios", method="POST", body=denied_update) == (
        403,
        {"error": "scenario_denied"},
    )
    comparison_status, comparison = invoke(alex_app, path="/scenarios/expedited-atlas/comparison")
    assert comparison_status == 200
    route_change = comparison["comparison"]["routes"][0]
    assert route_change["current"]["version"] == 1
    assert route_change["current"]["description"] == "Complete the standard security review."
    assert route_change["proposed"]["description"] == "Use the expedited security review."
    assert {item["goal_id"] for item in comparison["impacts"]} == {
        parent_id,
        requirement_id,
    }
    assert comparison["target_goals"] == draft["target_goals"]
    assert {item["goal_id"]: item["goal_title"] for item in comparison["impacts"]} == {
        parent_id: parent["goal"]["desired_state"],
        requirement_id: requirement["goal"]["desired_state"],
    }
    _, before = invoke(alex_app, path=f"/goals/{parent_id}/focus")
    assert before["graph"]["routes"][0]["version"] == 1
    assert before["graph"]["routes"][0]["description"] == "Complete the standard security review."
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/routes/atlas-route",
            method="PUT",
            body={
                "command_id": "concurrent-route-change",
                "expected_version": 1,
                "route": {
                    "route_id": "atlas-route",
                    "parent_goal_id": parent_id,
                    "description": "A concurrent operator route.",
                    "rationale": "This change makes the original Scenario base stale.",
                    "status": "active",
                    "requirement_goal_ids": [outside_id],
                },
            },
        )[0]
        == 200
    )
    stale_status, stale = invoke(
        alex_app,
        path="/scenarios/expedited-atlas/accept",
        method="POST",
        body={"command_id": "stale-expedited-route", "expected_version": 1},
    )
    assert stale_status == 409 and stale == {"error": "scenario_conflict"}
    stale_comparison = invoke(alex_app, path="/scenarios/expedited-atlas/comparison")[1]
    assert stale_comparison["comparison"]["scenario"]["allowed_actions"] == ["reject"]
    assert {goal["goal_id"]: goal["title"] for goal in stale_comparison["target_goals"]} == {
        parent_id: parent["goal"]["desired_state"],
        requirement_id: requirement["goal"]["desired_state"],
        outside_id: outside["goal"]["desired_state"],
    }
    assert {impact["goal_id"] for impact in stale_comparison["impacts"]} == {
        parent_id,
        requirement_id,
        outside_id,
    }
    with monkeypatch.context() as revoked:
        revoked.setattr(
            runtime.scenario_service, "_authorizer", lambda p, g: g.goal_id != outside_id
        )
        assert invoke(alex_app, path="/scenarios/expedited-atlas/comparison") == (
            403,
            {"error": "scenario_denied"},
        )
    scenario_body["command_id"] = "refresh-expedited-route"
    scenario_body["expected_version"] = 1
    scenario_body["route_changes"][0]["expected_version"] = 2
    updated_status, updated = invoke(alex_app, path="/scenarios", method="POST", body=scenario_body)
    assert updated_status == 200 and updated["version"] == 2
    accepted_status, accepted = invoke(
        alex_app,
        path="/scenarios/expedited-atlas/accept",
        method="POST",
        body={"command_id": "accept-expedited-route", "expected_version": 2},
    )
    assert accepted_status == 200 and accepted["status"] == "accepted"
    assert accepted["allowed_actions"] == []
    replay_status, replay = invoke(
        alex_app,
        path="/scenarios/expedited-atlas/accept",
        method="POST",
        body={"command_id": "accept-expedited-route", "expected_version": 99},
    )
    assert replay_status == 200 and replay == accepted
    _, after = invoke(alex_app, path=f"/goals/{parent_id}/focus")
    assert after["graph"]["routes"][0]["version"] == 3
    assert after["graph"]["routes"][0]["description"] == "Use the expedited security review."
    assert invoke(alex_app, path="/scenarios/expedited-atlas")[1] == accepted
    assert [item["scenario_id"] for item in invoke(alex_app, path="/scenarios")[1]] == [
        "expedited-atlas"
    ]
    rejected_body = {
        **scenario_body,
        "command_id": "draft-rejected-route",
        "expected_version": 0,
        "scenario_id": "rejected-atlas",
    }
    rejected_body["route_changes"][0]["expected_version"] = 3
    assert invoke(alex_app, path="/scenarios", method="POST", body=rejected_body)[0] == 200
    rejected_status, rejected = invoke(
        alex_app,
        path="/scenarios/rejected-atlas/reject",
        method="POST",
        body={"command_id": "reject-atlas-route", "expected_version": 1},
    )
    assert rejected_status == 200 and rejected["status"] == "rejected"
    assert (
        invoke(alex_app, path=f"/goals/{parent_id}/focus")[1]["graph"]["routes"][0]["version"] == 3
    )

    authority_body = {
        "binding_id": "atlas-approval",
        "subject_object_id": str(alex.object_id),
        "scope": "approval",
        "target_goal_ids": [parent_id, requirement_id],
        "rationale": "Alex may approve and explicitly delegate this launch decision.",
        "basis_evidence_ids": [parent["evidence_id"]],
        "delegable": True,
    }
    authority_status, authority = invoke(
        alex_app,
        path=f"/goals/{parent_id}/authority/atlas-approval",
        method="PUT",
        body={
            "command_id": "authorize-alex",
            "expected_version": 0,
            "binding": authority_body,
        },
    )
    assert authority_status == 200 and authority["delegable"] is True
    decision_body = {
        "command_id": "request-atlas-release",
        "expected_version": 0,
        "decision": {
            "decision_id": "atlas-release",
            "question": "Should Atlas ship under the approved exception?",
            "blocking_reason": "The release needs an explicit approver.",
            "authority_binding_id": "atlas-approval",
            "required_scope": "approval",
            "related_goal_ids": [parent_id],
            "options": [
                {"option_id": "approve", "description": "Approve release."},
                {"option_id": "decline", "description": "Decline release."},
            ],
            "basis_evidence_ids": [parent["evidence_id"]],
        },
    }
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/decisions/atlas-release",
            method="PUT",
            body=decision_body,
        )[0]
        == 200
    )
    delegation_status, delegation = invoke(
        alex_app,
        path="/delegations",
        method="POST",
        body={
            "command_id": "delegate-atlas-approval",
            "expected_version": 0,
            "delegation_id": "atlas-priya-approval",
            "parent_binding_id": "atlas-approval",
            "delegate_object_id": str(priya.object_id),
            "scope": "approval",
            "target_goal_ids": [parent_id],
            "rationale": "Priya is covering the release approval.",
        },
    )
    assert delegation_status == 200 and delegation["status"] == "proposed"
    assert delegation["allowed_actions"] == ["revoke"]
    assert delegation["delegator_name"] == "Alex" and delegation["delegate_name"] == "Priya"
    assert delegation["target_goals"] == [
        {"goal_id": parent_id, "title": parent["goal"]["desired_state"]}
    ]
    assert invoke(priya_app, path="/delegations")[1]["items"][0]["allowed_actions"] == ["accept"]
    broadened_status, broadened = invoke(
        alex_app,
        path="/delegations",
        method="POST",
        body={
            "command_id": "broaden-atlas-approval",
            "expected_version": 0,
            "delegation_id": "invalid-broad-delegation",
            "parent_binding_id": "atlas-approval",
            "delegate_object_id": str(priya.object_id),
            "scope": "approval",
            "target_goal_ids": [parent_id, outside_id],
            "rationale": "This must be rejected because it broadens authority.",
        },
    )
    assert broadened_status == 409 and broadened == {"error": "delegation_conflict"}
    assert invoke(priya_app, path="/waiting-on-you") == (200, {"items": []})
    wrong_actor_status, wrong_actor = invoke(
        alex_app,
        path="/delegations/atlas-priya-approval/accept",
        method="POST",
        body={"command_id": "wrong-actor-accept", "expected_version": 1},
    )
    assert wrong_actor_status == 409 and wrong_actor == {"error": "delegation_conflict"}
    accept_status, delegated = invoke(
        priya_app,
        path="/delegations/atlas-priya-approval/accept",
        method="POST",
        body={"command_id": "accept-atlas-approval", "expected_version": 1},
    )
    assert accept_status == 200 and delegated["status"] == "accepted"
    assert delegated["allowed_actions"] == []
    assert delegated["delegator_name"] == "Alex" and delegated["delegate_name"] == "Priya"
    assert delegated["target_goals"] == delegation["target_goals"]
    assert invoke(alex_app, path="/delegations")[1]["items"][0]["allowed_actions"] == ["revoke"]
    assert (
        invoke(
            alex_app,
            path="/delegations",
            method="POST",
            body={
                "command_id": "delegate-security-approval",
                "expected_version": 0,
                "delegation_id": "security-priya-approval",
                "parent_binding_id": "atlas-approval",
                "delegate_object_id": str(priya.object_id),
                "scope": "approval",
                "target_goal_ids": [requirement_id],
                "rationale": "Priya separately covers the security Goal.",
            },
        )[0]
        == 200
    )
    assert (
        invoke(
            priya_app,
            path="/delegations/security-priya-approval/accept",
            method="POST",
            body={"command_id": "accept-security-approval", "expected_version": 1},
        )[0]
        == 200
    )
    _, priya_waiting = invoke(priya_app, path="/waiting-on-you")
    assert [item["item_id"] for item in priya_waiting["items"]] == ["atlas-release"]
    commit_status, committed = invoke(
        priya_app,
        path="/decisions/atlas-release/commit",
        method="POST",
        body={
            "command_id": "priya-approves-atlas",
            "expected_version": 1,
            "chosen_option_id": "approve",
        },
    )
    assert commit_status == 200
    assert committed["committed_by"] == str(priya.object_id)
    assert committed["committed_via_delegation_id"] == "atlas-priya-approval"
    assert invoke(priya_app, path="/waiting-on-you") == (200, {"items": []})

    decision_body["command_id"] = "request-atlas-followup"
    decision_body["decision"] = {
        **decision_body["decision"],
        "decision_id": "atlas-followup",
        "question": "Should the expedited route remain active?",
    }
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/decisions/atlas-followup",
            method="PUT",
            body=decision_body,
        )[0]
        == 200
    )
    assert [item["item_id"] for item in invoke(priya_app, path="/waiting-on-you")[1]["items"]] == [
        "atlas-followup"
    ]
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/authority/atlas-approval",
            method="PUT",
            body={
                "command_id": "revoke-parent-approval",
                "expected_version": 1,
                "binding": {**authority_body, "status": "revoked"},
            },
        )[0]
        == 200
    )
    assert invoke(priya_app, path="/waiting-on-you") == (200, {"items": []})
    assert (
        invoke(
            alex_app,
            path=f"/goals/{parent_id}/authority/atlas-approval",
            method="PUT",
            body={
                "command_id": "restore-parent-approval",
                "expected_version": 2,
                "binding": authority_body,
            },
        )[0]
        == 200
    )
    assert [item["item_id"] for item in invoke(priya_app, path="/waiting-on-you")[1]["items"]] == [
        "atlas-followup"
    ]
    revoked_status, revoked = invoke(
        alex_app,
        path="/delegations/atlas-priya-approval/revoke",
        method="POST",
        body={"command_id": "revoke-atlas-approval", "expected_version": 2},
    )
    assert revoked_status == 200 and revoked["status"] == "revoked"
    assert invoke(priya_app, path="/waiting-on-you") == (200, {"items": []})
    assert not provider.requests
