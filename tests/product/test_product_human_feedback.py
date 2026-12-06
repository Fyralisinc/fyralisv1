"""Existing factual commands succeed through the actual browser host after correction."""

import json
from dataclasses import replace

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.goals.test_goal_outcome_service import outcomes as outcomes
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import register_object

ORIGIN = "http://127.0.0.1:5199"
SECRET = "native-human-feedback-browser-secret-0123456789"


def browser(runtime, policy, *, shaurya_workspace=False, invoice_review=None):
    app = ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(SECRET),
        policy=policy,
        origin=ORIGIN,
        secure_cookie=False,
        shaurya_workspace=shaurya_workspace,
        invoice_review=invoice_review,
    )
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    session = json.loads(raw)
    authorized = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
    return app, session, authorized


def test_admitted_clarification_corrects_request_then_saves_and_replays(clarifications):
    runtime, model, viewer, goal, _, service, command = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    runtime = replace(runtime, goal_clarifications=service)
    app, session, headers = browser(runtime, policy)
    assert session["operations"]["clarification"]
    calls = model.calls
    path = f"/goals/{goal.goal_id}/gap/clarifications"
    wrong = command.model_dump(mode="json") | {"question_id": "unrelated-question"}
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=wrong)
    assert status == 409
    correction = json.loads(raw)
    assert correction["error"] == "goal_clarification_conflict"
    assert "question" in correction["message"].lower()
    status, _, raw = invoke(
        app, method="POST", path=path, headers=headers, body=command.model_dump(mode="json")
    )
    assert status == 201, raw
    receipt = json.loads(raw)
    status, _, raw = invoke(
        app, method="POST", path=path, headers=headers, body=command.model_dump(mode="json")
    )
    assert status == 200 and json.loads(raw)["evidence_id"] == receipt["evidence_id"]
    assert json.loads(raw)["replayed"] and model.calls == calls
    source = runtime.evidence.get(viewer.tenant_id, receipt["evidence_id"], viewer)
    assert source.candidate.content == command.response_text


def test_outcome_report_corrects_stale_basis_then_retains_exact_source(outcomes):
    runtime, model, viewer, goal, proposal, accept = outcomes
    accepted = runtime.goal_next.accept(viewer, goal.goal_id, proposal.run_id, accept)
    expectation_id = accepted.acceptance.expectation_id
    actor = register_object(
        runtime.objects, viewer.tenant_id, "Mara", "browser-outcome-author", kind=ObjectKind.PERSON
    )
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        outcome_owner_object_ids=frozenset({goal.owner_object_id}),
        outcome_observation_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    runtime.goal_outcomes._observation_authorizer = policy.outcome_observation_authorizer
    app, session, headers = browser(runtime, policy)
    assert session["operations"]["outcome_observation"]
    calls = len(model.requests)
    command = {
        "command_id": "browser-observation",
        "expected_assessment_id": "stale-assessment",
        "text": "The team reports that the rollout is complete; measurement is still pending.",
    }
    path = f"/goals/{goal.goal_id}/expectations/{expectation_id}/observations"
    assert invoke(app, method="POST", path=path, headers=headers, body=command)[0] == 409
    command["expected_assessment_id"] = None
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=command)
    assert status == 201, raw
    receipt = json.loads(raw)
    assert invoke(app, method="POST", path=path, headers=headers, body=command)[0] == 200
    source = runtime.evidence.get(viewer.tenant_id, receipt["evidence_id"], viewer)
    assert source.candidate.content == command["text"]
    assert len(model.requests) == calls
    status, _, raw = invoke(
        app,
        method="GET",
        path=path,
        headers=headers,
    )
    assert status == 200, raw
    reports = json.loads(raw)
    assert reports["complete"] and reports["next_cursor"] is None
    assert reports["items"][0]["text"] == command["text"]
    assert reports["items"][0]["author_name"] == "Mara"
    assert reports["items"][0]["can_correct"]
    correction = command | {
        "command_id": "browser-observation-correction",
        "corrects_evidence_id": reports["items"][0]["evidence_id"],
        "text": "Correction: rollout is complete for one cohort; the second is still underway.",
    }
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=correction)
    assert status == 201, raw
    corrected_id = json.loads(raw)["evidence_id"]
    status, _, raw = invoke(app, method="GET", path=path, headers=headers)
    assert status == 200
    reports = json.loads(raw)
    assert len(reports["items"]) == 2 and reports["items"][0]["evidence_id"] == corrected_id
    assert reports["items"][0]["corrects_evidence_id"] == receipt["evidence_id"]
    assert runtime.evidence.get(viewer.tenant_id, receipt["evidence_id"], viewer) == source
    assert len(model.requests) == calls
    first = runtime.goal_outcomes.observations(viewer, goal.goal_id, expectation_id, limit=1)
    assert len(first["items"]) == 1 and first["next_cursor"] and not first["complete"]
    second = runtime.goal_outcomes.observations(
        viewer, goal.goal_id, expectation_id, cursor=first["next_cursor"], limit=1
    )
    assert second["items"][0]["evidence_id"] == receipt["evidence_id"]
    assert second["complete"] and second["next_cursor"] is None
    from fyralis.foundation import AccessLabel

    runtime.evidence.append_for_identity(
        source.candidate.model_copy(
            update={
                "source_item_key": "private-report",
                "content": "PRIVATE observation must remain inaccessible.",
                "access": AccessLabel(
                    tenant_id=viewer.tenant_id, required_compartments=frozenset({"private-report"})
                ),
            }
        ),
        "private-observation-seed",
    )
    visible = runtime.goal_outcomes.observations(viewer, goal.goal_id, expectation_id)
    assert len(visible["items"]) == 2 and "PRIVATE" not in json.dumps(visible)
    assert len(model.requests) == calls


def test_saved_clarification_returns_through_new_authenticated_session(
    clarifications, connection_factory
):
    from fyralis.answering import PostgresGoalGapStore
    from fyralis.app.goal_gaps import GoalGapService
    from fyralis.app.human_goal_evidence import read_goal_replies
    from fyralis.foundation import PrincipalId
    from fyralis_evaluation.goals.gap_cases import gap_config

    runtime, model, viewer, goal, _, service, command = clarifications(inquiry=True)
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    gaps = GoalGapService(
        connection_factory,
        answering=runtime.answering,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        store=PostgresGoalGapStore(connection_factory),
        config=gap_config(),
        authorizer=policy.product_goal_authorizer,
    )
    runtime.goal_graphs._reader_authorizer = policy.product_goal_authorizer
    runtime = replace(runtime, goal_clarifications=service, goal_gaps=gaps)
    app, _, headers = browser(runtime, policy)
    calls = model.calls
    path = f"/goals/{goal.goal_id}/gap/clarifications"
    # Wrong request context is actionable; explicit correction succeeds at the same native boundary.
    body = command.model_dump(mode="json")
    status, _, raw = invoke(
        app, method="POST", path=path, headers=headers, body=body | {"request_key": "unrelated"}
    )
    assert status == 409 and "Reopen" in json.loads(raw)["message"]
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=body)
    assert status == 201, raw
    first = json.loads(raw)["evidence_id"]
    correction = body | {
        "command_id": "reply-correction",
        "response_text": "Correction: the issue date is still unknown.",
    }
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=correction)
    assert status == 201, raw
    saved = json.loads(raw)["evidence_id"]
    assert saved != first
    assert invoke(app, method="DELETE", path="/session", headers=headers)[0] == 200
    status, login_headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    returned_headers = ((b"cookie", login_headers["set-cookie"].split(";", 1)[0].encode()),)
    status, _, raw = invoke(
        app, method="GET", path=f"/goals/{goal.goal_id}/gap", headers=returned_headers
    )
    assert status == 200, raw
    assert json.loads(raw)["freshness"] == "stale"
    replies = json.loads(raw)["clarification_replies"]
    assert len(replies) == 1
    assert replies[0]["text"] == correction["response_text"]
    assert replies[0]["evidence_id"] == saved and replies[0]["request_key"] == body["request_key"]
    for route in (f"/goals/{goal.goal_id}/focus", "/company/cards", "/company/personal-goals"):
        status, _, raw = invoke(app, method="GET", path=route, headers=returned_headers)
        assert status == 200 and saved in raw.decode(), (route, status, raw)
    args = dict(
        goal_id=goal.goal_id,
        goal_version_id=command.goal_version_id,
        assessment_id=command.assessment_id,
        question_ids=(command.question_id,),
    )
    assert not read_goal_replies(
        connection_factory, viewer.model_copy(update={"principal_id": PrincipalId("other")}), **args
    )
    assert not read_goal_replies(connection_factory, viewer, **(args | {"goal_version_id": "old"}))
    assert not read_goal_replies(connection_factory, viewer, **(args | {"assessment_id": "other"}))
    assert not read_goal_replies(
        connection_factory, viewer, **(args | {"question_ids": ("other",)})
    )
    assert model.calls == calls
    # Owning a reply cannot bypass original-source revocation, even on the correction path.
    assessment = service._store.get_assessment(viewer, command.assessment_id)
    source_id = assessment.released.receipt.evidence_ids[0]
    with connection_factory() as connection:
        access = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (source_id,)
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (["receipt-revoked"], source_id),
        )
    hidden = gaps.get(viewer, goal.goal_id).current_gap
    assert hidden.freshness == "unavailable" and not hidden.clarification_replies
    for route in ("/company/cards", "/company/review-queue"):
        status, _, raw = invoke(app, method="GET", path=route, headers=returned_headers)
        assert status == 200 and saved not in raw.decode()
    import pytest

    from fyralis.app.goal_clarifications import GoalClarificationConflict, GoalClarificationDenied

    with pytest.raises(GoalClarificationDenied):
        service.submit(viewer, command.model_copy(update={"command_id": "revoked-correction"}))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (access, source_id),
        )
    assert gaps.get(viewer, goal.goal_id).current_gap.clarification_replies[0].evidence_id == saved
    for route in ("/company/cards", "/company/review-queue"):
        status, _, raw = invoke(app, method="GET", path=route, headers=returned_headers)
        assert status == 200 and saved in raw.decode()
    assert model.calls == calls
    # A newer assessment requires reviewing its question before a new reply.
    gaps.refresh(viewer, goal.goal_id, "after-founder-feedback")
    with pytest.raises(GoalClarificationConflict, match="Assessment changed"):
        service.submit(viewer, command.model_copy(update={"command_id": "obsolete-correction"}))
