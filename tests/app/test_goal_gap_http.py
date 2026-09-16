"""Thin Goal gap API and real ASGI -> service -> PostgreSQL -> bounded QA integration."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from fyralis.answering.goal_gap_store import PostgresGoalGapStore
from fyralis.answering.goal_gap_types import GoalGapConflict
from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.app.goal_gaps import GoalGapDenied, GoalGapService
from fyralis.foundation import PrincipalContext

PRINCIPAL = PrincipalContext(tenant_id="gap-api", principal_id="reader", policy_version=1)


def rendered(**value):
    return SimpleNamespace(**value, model_dump=lambda **_: value)


class Service:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def _record(self, method, *args, **kwargs):
        self.calls.append((method, args, kwargs))
        if self.error:
            raise self.error

    def get(self, *args):
        self._record("get", *args)
        return rendered(goal={"goal_id": "goal-one"}, current_gap=rendered(freshness="unassessed"))

    def history(self, *args, **kwargs):
        self._record("history", *args, **kwargs)
        return rendered(assessments=[], next_cursor=None)

    def request_refresh(self, *args):
        self._record("request_refresh", *args)
        return rendered(refresh_id="refresh-one", status="pending")

    def inspect_refresh(self, *args):
        self._record("inspect_refresh", *args)
        return rendered(refresh_id="refresh-one", status="completed")

    def run_refresh(self, *args):
        self._record("run_refresh", *args)
        return rendered(refresh_id="refresh-one", status="completed")


def invoke(
    app,
    *,
    path="/goals/goal-one/gap",
    method="GET",
    payload=None,
    body=None,
    query=b"",
    headers=None,
    messages=None,
):
    sent = []
    incoming = messages or [
        {"type": "http.request", "body": body if body is not None else json.dumps(payload).encode()}
    ]

    async def receive():
        return incoming.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": path,
                "method": method,
                "query_string": query,
                "headers": headers
                if headers is not None
                else [(b"content-type", b"application/json")],
            },
            receive,
            send,
        )
    )
    if not sent:
        return None, {}, None
    return sent[0]["status"], dict(sent[0]["headers"]), json.loads(sent[1]["body"])


def test_read_and_status_routes_never_start_inference():
    service = Service()
    app = GoalGapHttpApp(service, authenticate=lambda _: PRINCIPAL)
    assert invoke(app)[2] == {"freshness": "unassessed"}
    assert invoke(app, path="/goals/goal-one/gap/history", query=b"limit=7&cursor=older")[0] == 200
    assert service.calls[-1][2] == {"cursor": "older", "limit": 7}
    assert invoke(app, path="/goals/goal-one/gap/refreshes/refresh-one")[0] == 200
    assert all(call[0] in {"get", "history", "inspect_refresh"} for call in service.calls)
    assert all(call[1][0] is PRINCIPAL for call in service.calls)


def test_refresh_authenticates_and_only_queues_work():
    service = Service()
    seen = []

    def authenticate(headers):
        seen.append(headers)
        return PRINCIPAL if headers.get("authorization") == "Bearer valid" else None

    app = GoalGapHttpApp(service, authenticate=authenticate)
    status, headers, result = invoke(
        app,
        path="/goals/goal-one/gap/refresh",
        method="POST",
        payload={"command_id": "refresh-once"},
        headers=[(b"Content-Type", b"application/json"), (b"Authorization", b"Bearer valid")],
    )
    assert status == 202 and result["status"] == "pending"
    assert headers[b"cache-control"] == b"no-store"
    assert seen[0]["authorization"] == "Bearer valid"
    assert service.calls == [("request_refresh", (PRINCIPAL, "goal-one", "refresh-once"), {})]


@pytest.mark.parametrize("field", ["principal", "tenant_id", "compartments", "author", "goal_id"])
def test_refresh_json_cannot_supply_access_scope(field):
    service = Service()
    status, _, result = invoke(
        GoalGapHttpApp(service, authenticate=lambda _: PRINCIPAL),
        path="/goals/goal-one/gap/refresh",
        method="POST",
        payload={"command_id": "refresh-once", field: "private-forgery"},
    )
    assert status == 400 and result == {"error": "invalid_gap_request"}
    assert service.calls == []


@pytest.mark.parametrize(
    "query",
    [b"principal=private", b"limit=0", b"limit=33", b"limit=x", b"limit=1&limit=2", b"cursor"],
)
def test_history_bounds_and_query_scope(query):
    service = Service()
    assert (
        invoke(
            GoalGapHttpApp(service, authenticate=lambda _: PRINCIPAL),
            path="/goals/goal-one/gap/history",
            query=query,
        )[0]
        == 400
    )
    assert service.calls == []


@pytest.mark.parametrize(
    "error,status,code",
    [
        (GoalGapDenied("private owner"), 403, "goal_gap_denied"),
        (GoalGapConflict("private command"), 409, "goal_gap_conflict"),
        (RuntimeError("private database"), 500, "goal_gap_unavailable"),
    ],
)
def test_errors_are_safe(error, status, code):
    actual, _, result = invoke(GoalGapHttpApp(Service(error), authenticate=lambda _: PRINCIPAL))
    assert actual == status and result == {"error": code}


def test_routes_authentication_body_bound_and_disconnect():
    service = Service()
    app = GoalGapHttpApp(service, authenticate=lambda _: PRINCIPAL)
    assert invoke(app, path="/other")[0] == 404
    assert invoke(app, path="/goals/one/gap/unknown")[0] == 404
    assert invoke(app, method="POST")[0] == 405
    assert invoke(GoalGapHttpApp(service, authenticate=lambda _: None))[0] == 401
    path = "/goals/one/gap/refresh"
    assert invoke(app, path=path, method="POST", headers=[])[0] == 415
    assert invoke(app, path=path, method="POST", body=b"{")[0] == 400
    assert (
        invoke(
            app,
            path=path,
            method="POST",
            messages=[
                {"type": "http.request", "body": b" " * 40000, "more_body": True},
                {"type": "http.request", "body": b" " * 30000},
            ],
        )[0]
        == 413
    )
    assert invoke(app, path=path, method="POST", messages=[{"type": "http.disconnect"}])[0] is None
    assert service.calls == []


def test_real_asgi_refresh_release_read_history_and_retry(connection_factory):
    from fyralis.app import compose_runtime
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
    from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
    from tests.retrieval.conftest import principal

    case = CASES[0]

    class Provider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            if not request.search_results:
                return SemanticTurnResponse(calls=(SearchCall(questions=("Atlas readiness?",)),))
            source = next(
                item
                for search in request.search_results
                for item in search.results.visible_evidence
                if case.marker in item.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Atlas requires the unissued certificate; timing is unknown.",
                                factual=True,
                                citation_handles=(source.handle,),
                            ),
                        ),
                        coverage_statement="Visible records.",
                    ),
                )
            )

    provider = Provider()
    composed = compose_runtime(connection_factory, provider)
    goal, omitted, _ = seed_gap_case(composed, case)
    reader = principal(goal.tenant_id)
    service = GoalGapService(
        connection_factory,
        answering=composed.answering,
        retrieval=composed.retrieval,
        goals=composed.goals,
        store=PostgresGoalGapStore(connection_factory),
        config=gap_config(),
        authorizer=lambda principal, goal: True,
    )
    app = GoalGapHttpApp(service, authenticate=lambda _: reader)
    base = "/goals/" + goal.goal_id
    assert invoke(app, path=base + "/gap")[2]["freshness"] == "unassessed"
    status, _, pending = invoke(
        app, path=base + "/gap/refresh", method="POST", payload={"command_id": "api-refresh-one"}
    )
    assert status == 202 and provider.calls == 0
    completed = service.run_refresh(reader, pending["refresh_id"])
    assert completed.status == "completed" and provider.calls == 2
    read_status, headers, view = invoke(app, path=base)
    assert read_status == 200 and headers[b"cache-control"] == b"no-store"
    assert view["current_gap"]["freshness"] == "current"
    assert view["current_gap"]["answer"]["segments"][0]["citations"][0]["evidence_id"] == omitted
    status, _, replay = invoke(
        app, path=base + "/gap/refresh", method="POST", payload={"command_id": "api-refresh-one"}
    )
    assert status == 200 and replay["assessment_id"] == completed.assessment_id
    history_status, _, history = invoke(app, path=base + "/gap/history")
    assert history_status == 200 and len(history["assessments"]) == 1
    assert provider.calls == 2
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_assessments"
        ).fetchone() == (1,)
