"""All Ask entry points use one attributed native report boundary, without inference."""

import json
from dataclasses import replace

import pytest

from fyralis.app import GoalHostPolicy
from fyralis.evidence import resolve_native_signal_type
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_product_human_feedback import browser


@pytest.mark.parametrize("kind", ("update", "correction", "suggestion"))
@pytest.mark.parametrize("linked", (True, False))
def test_shared_ask_report_custody_replay_and_source(clarifications, kind, linked):
    runtime, model, viewer, goal, _, service, _ = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    app, _, headers = browser(replace(runtime, goal_clarifications=service), policy)
    calls = model.calls
    command = {
        "command_id": "shared-ask-report",
        "kind": kind,
        "text": "A test report, not an approved business decision.",
        "context": "The earlier overview is unconfirmed.",
    }
    if linked:
        command |= {"goal_id": goal.goal_id, "goal_version_id": goal.version_id}
        status, _, raw = invoke(
            app,
            method="POST",
            path="/ask/feedback",
            headers=headers,
            body=command | {"goal_version_id": "stale-version"},
        )
        assert status == 409 and "Goal changed" in json.loads(raw)["message"]
    denied, _, _ = invoke(
        app,
        method="POST",
        path="/ask/feedback",
        headers=tuple(h for h in headers if h[0] != b"x-fyralis-csrf"),
        body=command,
    )
    assert denied == 403
    status, _, raw = invoke(app, method="POST", path="/ask/feedback", headers=headers, body=command)
    assert status == 201, raw
    receipt = json.loads(raw)
    assert receipt["status"] == "saved_for_processing"
    status, _, raw = invoke(app, method="POST", path="/ask/feedback", headers=headers, body=command)
    assert status == 200 and json.loads(raw) == receipt | {"replayed": True}
    source = runtime.evidence.get(viewer.tenant_id, receipt["evidence_id"], viewer)
    assert source.candidate.content == (
        command["text"]
        + "\n\nQuoted reading context (not independently verified):\n"
        + command["context"]
    )
    attrs = dict(source.candidate.attributes)
    assert attrs["actor_object_id"] == str(actor) and attrs["feedback_kind"] == kind
    assert (attrs.get("goal_id") == goal.goal_id) == linked
    assert str(source.candidate.source_instance_id) == "fyralis:human-feedback:v1"
    assert (
        resolve_native_signal_type(source.candidate.source_instance_id, source.candidate.attributes)
        == "human_feedback.event.content"
    )
    with runtime.connect() as connection:
        assert connection.execute(
            "SELECT status,identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
            (receipt["evidence_id"],),
        ).fetchone() == ("pending", False)
    status, _, raw = invoke(
        app, method="GET", path="/evidence/" + receipt["evidence_id"], headers=headers
    )
    assert status == 200 and json.loads(raw)["content"] == source.candidate.content
    assert (
        invoke(
            app,
            method="POST",
            path="/ask/feedback",
            headers=headers,
            body=command | {"text": "Changed payload"},
        )[0]
        == 409
    )
    assert model.calls == calls


def test_ask_report_preserves_denial_and_rejects_blank_input(clarifications):
    runtime, _model, viewer, goal, _, service, _ = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    app, _, headers = browser(
        replace(runtime, goal_clarifications=service),
        GoalHostPolicy(
            principal=viewer,
            actor_object_id=actor,
            product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        ),
    )
    command = {"command_id": "no-write", "text": "Company update"}
    assert invoke(app, method="POST", path="/ask/feedback", headers=headers, body=command)[0] == 403
    assert (
        invoke(
            app,
            method="POST",
            path="/ask/feedback",
            headers=headers,
            body=command | {"text": "   "},
        )[0]
        == 400
    )
