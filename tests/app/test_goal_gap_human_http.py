"""Real authenticated human routes preserve original replies and explicit intent revision."""

import pytest

from fyralis.app.goal_declarations import GoalDeclarationService
from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.retrieval import BootstrapMode, PostgresRetrieval
from tests.app.test_goal_gap_http import invoke
from tests.goals.test_goal_clarifications import clarifications as clarifications


def test_http_reply_then_explicit_revision_have_distinct_effects(clarifications, monkeypatch):
    app, provider, reader, goal, _assessment, replies, request = clarifications()
    declarations = GoalDeclarationService(replies._connect, authorizer=replies._authorizer)
    http = GoalGapHttpApp(
        app.goal_gaps,
        authenticate=lambda _: reader,
        clarifications=replies,
        declarations=declarations,
    )
    original_bootstrap = PostgresRetrieval.bootstrap

    def bootstrap(self, tenant_id, principal, request, **kwargs):
        if request.mode == BootstrapMode.ANSWER:
            assert not request.scope_id.startswith(("goal-clarification:", "goal-revision:"))
        return original_bootstrap(self, tenant_id, principal, request, **kwargs)

    monkeypatch.setattr(PostgresRetrieval, "bootstrap", bootstrap)
    calls = provider.calls
    path = f"/goals/{goal.goal_id}/gap/clarifications"
    status, headers, first = invoke(
        http, path=path, method="POST", payload=request.model_dump(mode="json")
    )
    assert status == 201 and headers[b"cache-control"] == b"no-store"
    source = app.evidence.get(reader.tenant_id, first["evidence_id"], reader)
    assert source.candidate.content == request.response_text
    status, _, replay = invoke(
        http, path=path, method="POST", payload=request.model_dump(mode="json")
    )
    assert status == 200 and replay["replayed"]
    revision = {
        "command_id": "http-revise",
        "goal_id": goal.goal_id,
        "expected_version_id": goal.version_id,
        "desired_state": "Launch Atlas by October 15.",
    }
    status, _, revised = invoke(
        http, path=f"/goals/{goal.goal_id}/revise", method="POST", payload=revision
    )
    assert status == 201 and revised["goal"]["version"] == goal.version + 1
    assert revised["goal"]["desired_state"] == revision["desired_state"]
    declaration = app.evidence.get(reader.tenant_id, revised["evidence_id"], reader)
    assert declaration.candidate.content.startswith(revision["desired_state"])
    assert declaration.evidence_id != source.evidence_id
    status, _, replay = invoke(
        http, path=f"/goals/{goal.goal_id}/revise", method="POST", payload=revision
    )
    assert status == 200 and replay["replayed"]
    revision["command_id"] = "http-stale-version"
    assert (
        invoke(http, path=f"/goals/{goal.goal_id}/revise", method="POST", payload=revision)[0]
        == 409
    )
    assert provider.calls == calls


@pytest.mark.parametrize("route", ["clarification", "revise"])
def test_human_routes_bind_authentication_and_path_goal(clarifications, route):
    app, provider, reader, goal, _assessment, replies, request = clarifications()
    declarations = GoalDeclarationService(replies._connect, authorizer=replies._authorizer)
    http = GoalGapHttpApp(
        app.goal_gaps,
        authenticate=lambda _: reader,
        clarifications=replies,
        declarations=declarations,
    )
    if route == "clarification":
        path = "/goals/another-goal/gap/clarifications"
        payload = request.model_dump(mode="json")
        expected = 403
    else:
        path = "/goals/another-goal/revise"
        payload = {
            "command_id": "wrong-path",
            "goal_id": goal.goal_id,
            "expected_version_id": goal.version_id,
            "desired_state": "A new target.",
        }
        expected = 400
    assert invoke(http, path=path, method="POST", payload=payload)[0] == expected
    http = GoalGapHttpApp(
        app.goal_gaps,
        authenticate=lambda _: None,
        clarifications=replies,
        declarations=declarations,
    )
    assert invoke(http, path=path, method="POST", payload=payload)[0] == 401
    assert provider.calls == 2
