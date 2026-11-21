"""Goal conversation discovery owns metadata only; saved replies keep their native reader."""

import asyncio
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp

PRINCIPAL = PrincipalContext(tenant_id="tenant-a", principal_id="viewer", policy_version=1)


def request(app, path="/ask/history", **query):
    async def run():
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "method": "GET",
                "path": path,
                "query_string": urlencode(query).encode(),
                "headers": [],
            },
            receive,
            send,
        )
        return sent[0]["status"], json.loads(sent[-1]["body"])

    return asyncio.run(run())


def application(*, allowed=True, version="goal-version", authenticated=True):
    events = []

    class Store:
        def completed_for_goal(self, principal, goal_id, goal_version_id, *, cursor=None):
            events.append(("metadata", principal, goal_id, goal_version_id, cursor))
            if cursor == "foreign-cursor":
                raise PermissionError("Cursor outside selected Goal")
            return {"request_ids": ["saved-2", "saved-1"], "next_cursor": None}

        def read(self, principal, request_id):
            events.append(("saved-read", request_id))
            return {
                "status": "completed",
                "request_id": request_id,
                "question_request": {"goal_id": "goal-a"},
            }

        def answer(self, *args):
            raise QuestionNotAnswered("Saved inputs withdrawn")

        def run(self, *args, **kwargs):
            raise AssertionError("History must never dispatch a model")

    def goal_reader(principal, goal_id):
        events.append(("goal-purpose", principal, goal_id))
        if not allowed:
            raise PermissionError("Goal read purpose denied")
        return SimpleNamespace(goal=SimpleNamespace(version_id=version))

    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=Store()),
        authenticate=lambda _: PRINCIPAL if authenticated else None,
        goal_reader=goal_reader,
    )
    return app, events


def test_history_discovers_ids_after_exact_goal_read_without_answers_or_execution():
    app, events = application()
    status, body = request(app, goal_id="goal-a", goal_version_id="goal-version")
    assert status == 200 and body == {"request_ids": ["saved-2", "saved-1"], "next_cursor": None}
    assert events == [
        ("goal-purpose", PRINCIPAL, "goal-a"),
        ("metadata", PRINCIPAL, "goal-a", "goal-version", None),
    ]
    assert "answer" not in body and "query" not in body


@pytest.mark.parametrize("settings", [{"allowed": False}, {"version": "new-version"}])
def test_history_denies_wrong_purpose_or_goal_version_before_journal_discovery(settings):
    app, events = application(**settings)
    assert request(app, goal_id="goal-a", goal_version_id="goal-version")[0] == 403
    assert len(events) == 1 and events[0][0] == "goal-purpose"


def test_history_authentication_and_invalid_scope_do_not_read_journal():
    app, events = application(authenticated=False)
    assert request(app, goal_id="goal-a", goal_version_id="goal-version")[0] == 401
    assert not events
    app, events = application()
    assert request(app, goal_id="goal-a")[0] == 400
    assert not events


def test_history_cursor_scope_and_saved_source_withdrawal_remain_native_denials():
    app, events = application()
    assert (
        request(app, goal_id="goal-a", goal_version_id="goal-version", cursor="foreign-cursor")[0]
        == 403
    )
    assert request(app, path="/ask/saved-1")[0] == 422
    assert events[-1] == ("saved-read", "saved-1")
