"""A reserved Goal handoff identifier is not an issued Work record."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fyralis.product.goal_work import ProductGoalWorkHttpApp
from fyralis.product.work import ProductWorkHttpApp
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.execution.test_http import call
from tests.support.goal_work_loop import advance_until, install_world


def test_reserved_handoff_becomes_readable_only_after_native_work_admission(
    goal_company, tmp_path, monkeypatch
):
    runtime, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    state = advance_until(service, p, initial.pursuit_id, "handoff")
    entered, release = Event(), Event()
    prepare = host.work.prepare_command

    def held_prepare(*args):
        entered.set()
        assert release.wait(15), "Publication test did not release preparation"
        return prepare(*args)

    monkeypatch.setattr(host.work, "prepare_command", held_prepare)
    pursuit_api = ProductGoalWorkHttpApp(
        runtime.goal_next, host.execution, authenticate=lambda _: p
    )
    work_api = ProductWorkHttpApp(host.work, authenticate=lambda _: p)
    route = f"/goals/{goal.goal_id}/pursuits/{state.pursuit_id}"
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(service.advance_pursuit, p, state.pursuit_id)
        try:
            assert entered.wait(15), "Native handoff did not reach preparation"
            status, response = asyncio.run(call(pursuit_api, route))
            assert status == 200
            reserved = response["goal_pursuit"]
            assert reserved["phase"] == "handoff" and reserved["work_id"]
            assert asyncio.run(call(work_api, "/work/" + reserved["work_id"])) == (
                404,
                {"error": "work_unavailable"},
            )
            assert effects.read_text() == "{}" and not model.decisions
        finally:
            release.set()
        launched = future.result(timeout=20)
    assert launched.phase == "execute" and launched.work_id == reserved["work_id"]
    before = launched.allowance
    status, response = asyncio.run(call(work_api, "/work/" + launched.work_id))
    assert status == 200 and response["work"]["request"]["command_id"] == launched.work_id
    assert response["work"]["status"] == "queued"
    assert service.read_pursuit(p, state.pursuit_id).allowance == before
    assert effects.read_text() == "{}" and not model.decisions
    assert asyncio.run(call(work_api, "/work/missing-work"))[0] == 404
    from fyralis.foundation import PrincipalId

    foreign = p.model_copy(update={"principal_id": PrincipalId("other-reader")})
    foreign_api = ProductWorkHttpApp(host.work, authenticate=lambda _: foreign)
    assert asyncio.run(call(foreign_api, "/work/" + launched.work_id))[0] == 404
    authorize_input = host.work.authorize_input
    monkeypatch.setattr(host.work, "authorize_input", lambda *_: False)
    assert asyncio.run(call(work_api, "/work/" + launched.work_id))[0] == 403
    monkeypatch.setattr(host.work, "authorize_input", authorize_input)
    assert asyncio.run(call(work_api, "/work/" + launched.work_id))[0] == 200
    assert service.read_pursuit(p, state.pursuit_id).allowance == before
