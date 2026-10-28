"""Native read contracts: bounded discovery, direct context, honest coverage and no inference."""

import json
from urllib.parse import urlencode

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_goal_projections import TOKEN, invoke, invoke_raw
from tests.retrieval.conftest import principal, register_object


def test_search_paging_direct_changes_and_personal_coverage(connection_factory, monkeypatch):
    tenant = TenantId("read-repairs")
    viewer = principal(tenant)
    provider = GoalProvider()
    seed = compose_runtime(connection_factory, provider)
    actor = register_object(seed.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    owner = register_object(seed.objects, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    owners = frozenset({owner.object_id})
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=owners,
        product_goal_owner_object_ids=owners,
    )
    runtime = compose_runtime(
        connection_factory,
        provider,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    for index in range(21):
        status, _ = invoke(
            app,
            path="/goals",
            method="POST",
            body={
                "command_id": f"goal-{index}",
                "owner_object_id": str(owner.object_id),
                "desired_state": f"Audit goal {index} is achieved.",
            },
        )
        assert status == 201
    status, page = invoke(app, path="/company/cards", query=b"limit=20")
    assert status == 200 and page["goal_index"]["next_cursor"]
    status, second = invoke(
        app,
        path="/company/cards",
        query=urlencode(
            {
                "limit": 20,
                "cursor": page["goal_index"]["next_cursor"],
            }
        ).encode(),
    )
    assert status == 200 and len(second["goal_index"]["goals"]) == 1
    target = second["goal_index"]["goals"][0]
    status, found = invoke(
        app,
        path="/company/cards",
        query=urlencode(
            {
                "q": target["desired_state"],
                "status": "active",
                "standing": "declared",
                "limit": 1,
            }
        ).encode(),
    )
    assert status == 200 and found["goal_index"]["goals"] == [target]
    assert found["goal_index"]["next_cursor"] is None
    # A continuation cannot be silently reused for different search criteria.
    assert (
        invoke(
            app,
            path="/company/cards",
            query=urlencode(
                {
                    "cursor": page["goal_index"]["next_cursor"],
                    "q": "different",
                }
            ).encode(),
        )[0]
        == 400
    )
    assert (
        invoke(
            app,
            path=f"/goals/{target['goal_id']}/home-preference",
            method="PUT",
            body={
                "goal_id": target["goal_id"],
                "pinned": True,
            },
        )[0]
        == 200
    )
    status, pinned = invoke(app, path="/company/cards", query=b"pinned=true")
    assert status == 200 and pinned["goal_index"]["goals"] == [target]
    # The critical personal/Ask reads must not walk the entire company for disclosure metadata.
    active_catalog = runtime.goals.active_catalog
    monkeypatch.setattr(
        runtime.goals,
        "active_catalog",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Eager company coverage blocks the personal read")
        ),
    )
    status, personal = invoke(app, path="/company/personal-goals")
    assert status == 200 and personal["core"]["assessment_coverage_available"]
    assert "assessment_coverage" not in personal["core"]
    status, attention = invoke(app, path="/ask", method="POST", body={"question": "What needs me?"})
    assert status == 200 and attention["visual_result"]["goal_ids"] == []
    assert attention["visual_result"]["complete"] is False
    assert attention["visual_result"]["assessment_coverage_available"]
    assert "assessment_coverage" not in attention["visual_result"]
    monkeypatch.setattr(runtime.goals, "active_catalog", active_catalog)
    status, coverage = invoke(app, path="/company/assessment-coverage")
    assert status == 200 and coverage["active_goals"] == 21
    assert coverage["assessed_goals"] == 0
    assert coverage["assessment_freshness_checked"] is False
    assert invoke(app, path="/company/assessment-coverage", token="invalid")[0] == 401
    with monkeypatch.context() as limited:
        limited.setattr(
            app._product._service, "_authorizer", lambda p, g: g.goal_id != target["goal_id"]
        )
        status, limited_coverage = invoke(app, path="/company/assessment-coverage")
        assert status == 200 and limited_coverage["active_goals"] == 20
    unconfigured = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=policy.model_copy(update={"product_goal_owner_object_ids": frozenset()}),
    )
    assert invoke(unconfigured, path="/company/assessment-coverage")[0] == 403
    status, changes = invoke(
        app,
        path="/ask",
        method="POST",
        body={
            "question": "What changed?",
            "goal_id": target["goal_id"],
        },
    )
    assert status == 200 and len(changes["visual_result"]["changes"]) == 1
    assert changes["visual_result"]["changes"][0]["goal_id"] == target["goal_id"]
    assert changes["visual_result"]["complete"] is True
    assert not provider.requests


def test_company_entry_pages_preserve_context_without_inventing_unassessed_goal_impact(
    maintained, monkeypatch
):
    from fyralis.foundation import RunId

    runtime, model, viewer, goal = maintained
    snapshot = runtime.retrieval.freeze_snapshot(
        viewer.tenant_id, viewer, RunId("context-expected")
    )
    state = runtime.object_states.load(viewer.tenant_id, viewer, snapshot, goal.grounded_object_ids)
    expected = {
        "state-entry:" + entry.entry_version_id: entry
        for target in state.targets
        for entry in (target.current.active_entries if target.current else ())
    }
    assert expected  # These are durable native State records seeded by the core scenario.
    policy = GoalHostPolicy(
        principal=viewer, product_goal_owner_object_ids=frozenset({goal.owner_object_id})
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    original = runtime.object_states.load
    reads = []

    def observed(*args):
        reads.append(args[-1])
        return original(*args)

    monkeypatch.setattr(runtime.object_states, "load", observed)
    status, cards = invoke(app, path="/company/cards")
    assert status == 200 and reads == [] and cards["state_changes"] == []
    status, unassessed = invoke(app, path=f"/goals/{goal.goal_id}/context")
    assert status == 200 and unassessed["complete"]
    assert unassessed["state_changes"] == [] and unassessed["capabilities"] == []
    context_pages = []
    cursor = None
    while True:
        query = urlencode({"limit": 1, **({"cursor": cursor} if cursor else {})}).encode()
        status, context = invoke(app, path="/company/context", query=query)
        assert status == 200, context
        context_pages.append(context)
        assert len(context["state_changes"]) + len(context["capabilities"]) <= 1
        assert context["goal_id"] is None
        cursor = context["next_cursor"]
        if cursor is None:
            break
    assert context_pages and context_pages[-1]["complete"]
    changes = [change for page in context_pages for change in page["state_changes"]]
    assert set(expected) <= {change["change_id"] for change in changes}
    for change in changes:
        if change["change_id"] not in expected:
            continue
        entry = expected[change["change_id"]]
        assert change["current_statement"] == entry.statement
        assert change["evidence_ids"] == [str(value) for value in entry.full_support_evidence_ids]
        assert change["goal_impacts"] == []  # Unassessed topic membership is not impact.
    assert not model.requests


def test_assessment_publication_updates_product_token_without_goal_revision(maintained):
    runtime, model, viewer, goal = maintained
    policy = GoalHostPolicy(
        principal=viewer, product_goal_owner_object_ids=frozenset({goal.owner_object_id})
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)

    def token():
        status, _, body = invoke_raw(app, path="/events")
        assert status == 200
        return json.loads(body.split("data: ", 1)[1])["publication_sequence"]

    before = token()
    calls_before = len(model.requests)
    runtime.goal_gaps.request_refresh(viewer, goal.goal_id, "read-only-status-transition")
    queued_token = token()
    assert queued_token != before
    status, queued = invoke(app, path=f"/goals/{goal.goal_id}/focus", query=b"context=brief")
    assert status == 200 and queued["gap"]["refresh_state"] == "pending"
    assert queued["goal"]["version_id"] == goal.version_id
    assert len(model.requests) == calls_before
    work = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert work.processed == work.next_processed == 1
    calls = len(model.requests)
    assert token() != queued_token
    status, focus = invoke(app, path=f"/goals/{goal.goal_id}/focus", query=b"context=brief")
    assert status == 200 and focus["goal"]["version_id"] == goal.version_id
    assert focus["gap"]["assessment_id"] and focus["latest_next"]["status"] == "completed"
    assert focus["gap"]["refresh_state"] == "idle"
    assert len(model.requests) == calls


def test_adopted_child_survives_a_different_latest_recommendation(
    next_core, connection_factory, monkeypatch
):
    from fyralis.answering import GoalNextResolveRequest
    from fyralis.product.goals import ProductGoalService
    from tests.goals.test_goal_next_core import test_goal_acceptance_is_atomic_and_owner_authorized

    test_goal_acceptance_is_atomic_and_owner_authorized(next_core, connection_factory, monkeypatch)
    original, model, reader, goal, gaps, next_service = next_core
    model.recommendation = None
    assessed = gaps.refresh(reader, goal.goal_id, "later-assessment")
    question = next_service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="later-question",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    assert question.answer.goal_next.recommendation.type == "question"
    authorized_runtime = compose_runtime(
        connection_factory,
        model,
        goal_graph_reader_authorizer=lambda p, g: True,
    )
    product = ProductGoalService(
        connect=connection_factory,
        retrieval=original.retrieval,
        goals=original.goals,
        gaps=gaps,
        goal_next=next_service,
        graph=authorized_runtime.goal_graphs,
        object_states=original.object_states,
        authorizer=lambda p, g: True,
    )
    calls = len(model.requests)
    focused = product.focus(reader, goal.goal_id, include_state=False)
    assert focused.latest_next.run_id == question.run_id
    assert len(focused.workstreams) == 1
    assert focused.workstreams[0].title == "Establish reliable certificate delivery."
    assert focused.workstreams[0].workstream_id.startswith("goal-work:")
    assert focused.workstreams[0].status == "unknown"
    assert focused.workstreams[0].actor_object_ids == ()  # Organization ownership is not a person.
    assert len(model.requests) == calls
