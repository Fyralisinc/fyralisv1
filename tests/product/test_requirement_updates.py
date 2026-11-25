"""A narrow human-report lane must work without enabling other company commands or models."""

import json
from dataclasses import replace

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.app.goal_declarations import GoalDeclarationGrant, ReviseGoalRequest
from fyralis.product import ProductGoalBrowserHttpApp
from scripts.serve_company_preview import preview_host
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_company_preview import ORIGIN, SECRET, session


def test_feedback_only_host_corrects_saves_replays_and_reopens_without_models(
    clarifications, tmp_path
):
    runtime, model, viewer, goal, _, service, _ = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    runtime = replace(runtime, goal_clarifications=service)

    def app(enabled):
        return preview_host(
            ProductGoalBrowserHttpApp(
                runtime,
                bearer_secret=SecretStr(SECRET),
                policy=policy,
                origin=ORIGIN,
                secure_cookie=False,
            ),
            tmp_path,
            feedback_writes=enabled,
        )

    host = app(True)
    headers = (*session(host), (b"content-type", b"application/json"))
    code, _, raw = invoke(host, method="GET", path="/api/session", headers=headers)
    operations = json.loads(raw)["operations"]
    assert code == 200 and operations["feedback"]
    assert not any(
        operations[k]
        for k in ["company_write", "clarification", "goal_create", "decision_commit", "work"]
    )
    body = {
        "command_id": "requirement-update",
        "kind": "correction",
        "text": "  The certificate is ready — 東京.\nThe rollout is still pending.  ",
        "goal_id": goal.goal_id,
        "goal_version_id": "old-version",
        "context": json.dumps(
            {
                "condition_id": "certificate",
                "assessment_id": "read-earlier",
                "label": "Certificate issued",
            }
        ),
    }
    calls = model.calls
    assert (
        invoke(host, method="POST", path="/api/ask/feedback", headers=headers, body=body)[0] == 409
    )
    body["goal_version_id"] = goal.version_id
    assert invoke(host, method="POST", path="/api/ask/feedback", body=body)[0] == 401
    assert (
        invoke(
            host,
            method="POST",
            path="/api/ask/feedback",
            headers=tuple(h for h in headers if h[0] != b"x-fyralis-csrf"),
            body=body,
        )[0]
        == 403
    )
    code, _, raw = invoke(host, method="POST", path="/api/ask/feedback", headers=headers, body=body)
    assert code == 201, raw
    receipt = json.loads(raw)
    assert receipt["status"] == "saved_for_processing"
    code, _, raw = invoke(host, method="POST", path="/api/ask/feedback", headers=headers, body=body)
    assert code == 200 and json.loads(raw)["evidence_id"] == receipt["evidence_id"]
    assert json.loads(raw)["replayed"]
    cold = app(True)
    cold_headers = session(cold)
    code, _, raw = invoke(
        cold, method="GET", path="/api/evidence/" + receipt["evidence_id"], headers=cold_headers
    )
    assert code == 200 and json.loads(raw)["content"].startswith(body["text"])
    assert '"condition_id": "certificate"' in json.loads(raw)["content"]
    assert (
        invoke(
            host,
            method="POST",
            path="/api/ask/feedback",
            headers=headers,
            body={**body, "text": "Different command payload"},
        )[0]
        == 409
    )
    assert (
        invoke(
            host,
            method="POST",
            path="/api/ask/feedback",
            headers=headers,
            body={**body, "command_id": "foreign-goal", "goal_id": "not-owned"},
        )[0]
        == 403
    )
    for path in ["/api/goals", "/api/work", f"/api/goals/{goal.goal_id}/gap/clarifications"]:
        assert invoke(host, method="POST", path=path, headers=headers, body={})[0] == 403
    disabled = app(False)
    disabled_headers = session(disabled)
    assert (
        invoke(
            disabled, method="POST", path="/api/ask/feedback", headers=disabled_headers, body=body
        )[0]
        == 403
    )
    service._authorizer = None
    assert (
        invoke(
            host,
            method="POST",
            path="/api/ask/feedback",
            headers=headers,
            body={**body, "command_id": "revoked"},
        )[0]
        == 403
    )
    assert model.calls == calls


def test_unassessed_goal_revision_accepts_explicit_goal_scoped_correction(clarifications, tmp_path):
    runtime, model, viewer, goal, _, service, _ = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    runtime.goal_declarations._authorizer = lambda p, o: (
        GoalDeclarationGrant(actor_object_id=actor)
        if p == viewer and o == goal.owner_object_id
        else None
    )
    latest = runtime.goal_declarations.revise(
        viewer,
        ReviseGoalRequest(
            command_id="unassessed-revision",
            goal_id=goal.goal_id,
            expected_version_id=goal.version_id,
            desired_state=goal.desired_state + " Keep rollout separate.",
        ),
    ).goal
    runtime.goal_gaps._reader_authorizer = lambda p, g: p == viewer
    assert runtime.goal_gaps.get(viewer, goal.goal_id).current_gap.assessment_id is None
    runtime = replace(runtime, goal_clarifications=service)
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    host = preview_host(
        ProductGoalBrowserHttpApp(
            runtime,
            bearer_secret=SecretStr(SECRET),
            policy=policy,
            origin=ORIGIN,
            secure_cookie=False,
        ),
        tmp_path,
        feedback_writes=True,
    )
    headers = (*session(host), (b"content-type", b"application/json"))
    text = "Keep the exact correction — 東京"
    body = {
        "command_id": "old-check-update",
        "kind": "update",
        "text": text,
        "goal_id": goal.goal_id,
        "goal_version_id": goal.version_id,
        "context": json.dumps({"condition_id": "earlier-check"}),
    }
    calls = model.calls
    assert (
        invoke(host, method="POST", path="/api/ask/feedback", headers=headers, body=body)[0] == 409
    )
    corrected = body | {
        "command_id": "explicit-current-goal-update",
        "goal_version_id": latest.version_id,
        "context": json.dumps(
            {
                "goal_id": goal.goal_id,
                "goal_version_id": latest.version_id,
                "quoted_original_context": body["context"],
            }
        ),
    }
    code, _, raw = invoke(
        host, method="POST", path="/api/ask/feedback", headers=headers, body=corrected
    )
    assert code == 201, raw
    receipt = json.loads(raw)
    assert (
        invoke(host, method="POST", path="/api/ask/feedback", headers=headers, body=corrected)[0]
        == 200
    )
    code, _, raw = invoke(
        host, method="GET", path="/api/evidence/" + receipt["evidence_id"], headers=headers
    )
    assert code == 200 and text in json.loads(raw)["content"]
    assert (
        model.calls == calls
        and runtime.goal_gaps.get(viewer, goal.goal_id).current_gap.assessment_id is None
    )
