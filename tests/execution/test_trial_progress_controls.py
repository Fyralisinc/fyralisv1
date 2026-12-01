"""Fail fast on repeated uncorrected plans; cold replay preserves failed history."""

from types import SimpleNamespace

import pytest

from fyralis.execution import WorkRunner
from fyralis.foundation import FrozenClock
from scripts.goal_work_trial import TrialStopped
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.execution.test_runner import Script, advance, frame
from tests.execution.test_work_contract_audit import bound_frame, proposal
from tests.tools.test_dispatch import NOW, setup


def test_trial_stops_after_one_unsuccessful_plan_correction_but_accepts_a_repaired_plan():
    from scripts.goal_work_trial import check_work_progress

    dispatcher, _, _ = setup()
    runner = WorkRunner(dispatcher, Script([proposal("alias")] * 2), clock=FrozenClock(NOW))
    initial = bound_frame()
    first = advance(runner, initial)
    check_work_progress(initial, first)
    second = advance(runner, first)
    with pytest.raises(TrialStopped, match=r"repeated|correction"):
        check_work_progress(first, second)
    from tests.execution.test_work_contract_audit import ISSUED

    good = advance(
        WorkRunner(dispatcher, Script([proposal(ISSUED)]), clock=FrozenClock(NOW)), second
    )
    check_work_progress(second, good)
    assert good.plan_history and not good.invocations


def test_cold_replay_preserves_a_cancelled_work_instead_of_requiring_all_history_success(
    goal_company, tmp_path
):
    from datetime import timedelta

    from scripts.goal_work_trial import _cold_read
    from tests.execution.test_work import service as work_service

    runtime, host, p, goal, service, *_ = goal_company
    initial = service.start_pursuit(
        p, "retired-cold-trial", "Complete this goal.", goal.goal_id, goal.version_id
    )
    archived, _, _ = work_service(host.connect, [], clock=host.clock)
    request = frame(
        command_id="retired-work", deadline=host.clock.now() + timedelta(hours=1)
    ).request
    old = archived.submit(p, request)
    stopped = archived.control(
        p,
        request.command_id,
        command_id="cancel-retired",
        expected_version=old.version,
        kind="cancel",
    )
    assert stopped.status == "cancelled"
    from fyralis.foundation import PrincipalId

    other = p.model_copy(update={"principal_id": PrincipalId("unrelated-principal")})
    archived.submit(other, request.model_copy(update={"command_id": "unrelated-work"}))
    path = tmp_path / "world.json"
    path.write_text("{}")
    env = runtime, host, p, goal, service, initial, SimpleNamespace(path=path), None, None
    assert _cold_read(env, tmp_path)
    assert archived.read(p, request.command_id) == stopped
    assert service.read_pursuit(p, initial.pursuit_id).allowance.model_calls == 0
