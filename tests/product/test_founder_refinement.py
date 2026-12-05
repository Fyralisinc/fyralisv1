"""Provider-free founder recovery, private custody and bounded reading lanes."""

import asyncio
import json

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.foundation import PrincipalId
from scripts.serve_company_preview import preview_host
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.product.test_unified_ask import request as http_request


def test_private_follow_up_cas_cold_read_owner_revocation_and_explicit_discard(
    scene, tmp_path, monkeypatch
):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    def forbid_goal_detail(*args, **kwargs):
        raise AssertionError("Private writing must not load an assessment")

    monkeypatch.setattr(scene.runtime.goal_gaps, "get", forbid_goal_detail)
    scene.app._app._ask._allow_execution = False
    host = preview_host(scene.app, tmp_path)
    goal = scene.goals["Atlas"]
    text = "  Keep this exact follow-up — 東京\nDo not send it.  "
    body = {
        "key": "follow-up:company:" + goal.goal_id + ":v1:a1",
        "goal_id": goal.goal_id,
        "revision": 0,
        "value": {
            "conditionId": "certificate",
            "recipient": "Mara",
            "copiedRecipient": "",
            "materialRequest": False,
            "edits": {"certificate": text},
            "copies": {},
        },
        "recovery": {
            "title": "Follow-up · Atlas",
            "content": text,
            "goalId": goal.goal_id,
            "versionId": goal.version_id,
            "resume": "follow-up",
        },
    }

    def write(value, headers=scene.headers):
        return invoke(
            host, method="POST", path="/api/ask/follow-up-drafts", headers=headers, body=value
        )

    assert write(body, tuple(h for h in scene.headers if h[0] != b"x-fyralis-csrf"))[0] == 403
    code, _, raw = write(body)
    assert code == 200, raw
    assert json.loads(raw)["revision"] == 1
    assert write(body | {"value": body["value"] | {"recipient": "stale tab"}})[0] == 409
    fixed = body | {"revision": 1, "value": body["value"] | {"recipient": "Mara — corrected"}}
    assert write(fixed)[0] == 200
    cold = PostgresProductRequests(scene.runtime.connect)
    saved = cold.private_goal_writing(scene.viewer)
    assert (
        len(saved) == 1
        and saved[0]["value"]["edits"]["certificate"] == text
        and saved[0]["revision"] == 2
    )
    foreign = scene.viewer.model_copy(update={"principal_id": PrincipalId("other-founder")})
    assert cold.private_goal_writing(foreign) == []
    code, _, raw = invoke(
        host, method="GET", path="/api/ask/follow-up-drafts", headers=scene.headers
    )
    assert code == 200 and json.loads(raw)["drafts"][0]["value"]["recipient"] == "Mara — corrected"
    reader = scene.runtime.goal_gaps._reader_authorizer
    scene.runtime.goal_gaps._reader_authorizer = lambda *_: False
    assert write(fixed | {"revision": 2})[0] == 403
    code, _, raw = invoke(
        host, method="GET", path="/api/ask/follow-up-drafts", headers=scene.headers
    )
    assert code == 200 and json.loads(raw)["drafts"] == []
    scene.runtime.goal_gaps._reader_authorizer = reader
    assert write(fixed | {"revision": 2, "value": None, "recovery": None})[0] == 200
    assert cold.private_goal_writing(scene.viewer)[0]["value"] is None
    assert write(fixed | {"revision": 2})[0] == 409
    for path in ("/api/goals", "/api/work"):
        assert invoke(host, method="POST", path=path, headers=scene.headers, body={})[0] == 403
    assert not scene.author.turns


def test_native_catalog_finishes_while_heavy_read_is_waiting(scene, tmp_path):
    async def journey():
        entered = asyncio.Event()
        release = asyncio.Event()

        async def delayed(scope, receive, send):
            if scope["path"] == "/company/cards":
                entered.set()
                await release.wait()
            await scene.app(scope, receive, send)

        host = preview_host(delayed, tmp_path)
        heavy = asyncio.create_task(http_request(host, scene.headers, "/api/company/cards"))
        await entered.wait()
        try:
            code, body = await asyncio.wait_for(http_request(host, scene.headers, "/api/goals"), 2)
            assert code == 200 and body["goals"]
            assert not heavy.done()
            direct_code, direct = await http_request(scene.app, scene.headers, "/goals")
            assert direct_code == 200 and body["goals"] == direct["goals"]
        finally:
            release.set()
            await heavy
        assert not scene.author.turns

    asyncio.run(journey())


def test_native_ask_can_stop_its_admitted_request_before_provider_dispatch(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def journey():
        app = scene.app._app._ask
        for _ in range(4):
            await app._run_slots.acquire()
        try:
            goal = scene.goals["Atlas"]
            code, answer = await http_request(
                scene.app,
                scene.headers,
                "/ask",
                "POST",
                {
                    "request_id": "stop-before-dispatch",
                    "thread_id": "stop-thread",
                    "goal_id": goal.goal_id,
                    "goal_version_id": goal.version_id,
                    "question": "What remains for Atlas?",
                    "message_text": "What remains for Atlas?",
                },
            )
            assert code == 202, answer
            rid = answer["conversation_id"]
            code, stopped = await http_request(
                scene.app, scene.headers, "/ask/" + rid + "/cancel", "POST", {}
            )
            assert code == 200 and stopped["status"] == "cancelled"
            code, saved = await http_request(scene.app, scene.headers, "/ask/" + rid)
            assert code == 200 and saved["status"] == "cancelled"
            assert saved["query"] == "What remains for Atlas?"
            foreign = scene.viewer.model_copy(update={"principal_id": PrincipalId("other-founder")})
            import pytest

            with pytest.raises(PermissionError):
                scene.runtime.answering.product_requests.cancel(foreign, rid)
            assert not scene.author.turns
        finally:
            for task in app._tasks.values():
                task.cancel()
            await asyncio.gather(*app._tasks.values(), return_exceptions=True)
            for _ in range(4):
                app._run_slots.release()

    asyncio.run(journey())
