"""Fresh explicit capacity can retain a terminal unknown charge without settling it."""

from datetime import timedelta

import pytest

from fyralis.execution.goal_pursuit import PursuitAllowance
from fyralis.execution.store import WorkConflict
from fyralis.product.work_assignments import list_assignments, read_assignment
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def stopped_case(goal_company, tmp_path, *, terminal=True):
    runtime, host, p, goal, service, state, _model, effects = install_world(goal_company, tmp_path)
    current = service.pursuits.reserve(p, state.pursuit_id, "cutoff-contact", "model")
    if terminal:
        current = service.pursuits.settle(
            p,
            state.pursuit_id,
            "cutoff-contact",
            known=False,
            receipt={"http_status": 200, "failure": "TimeoutError"},
        )
    else:
        current = service.control_pursuit(
            p,
            state.pursuit_id,
            command_id="stop-inflight",
            expected_version=current.version,
            kind="cancel",
        )
    grant = dict(
        authorization_id="fresh-with-retained-liability",
        predecessor_id=state.pursuit_id,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        principal=p,
        retained_unsettled_requests=("cutoff-contact",),
        allowance=PursuitAllowance(
            model_limit=30, tool_limit=20, deadline=host.clock.now() + timedelta(minutes=15)
        ),
    )
    host.pursuit_restart_authorizer = lambda who, old, key: (
        grant if who == p and key == grant["authorization_id"] else None
    )
    return runtime, host, p, goal, service, current, effects, grant


def restart(service, p, old, grant):
    return service.restart_pursuit(
        p,
        old.pursuit_id,
        command_id="fresh-attempt",
        expected_version=old.version,
        authorization_id=grant["authorization_id"],
    )


def test_fresh_authorized_restart_executes_while_old_unknown_charge_stays_held(
    goal_company, tmp_path
):
    runtime, host, p, goal, service, old, effects, grant = stopped_case(goal_company, tmp_path)
    original = read_assignment(service, p, old.pursuit_id)
    assert original.assignment.assignment_id == old.pursuit_id
    assert original.assignment.status == "needs_attention" and not original.earlier_runs
    fresh = restart(service, p, old, grant)
    assert fresh.predecessor_id == old.pursuit_id and fresh.allowance.model_calls == 0
    assert not fresh.allowance.unsettled
    assert restart(service, p, old, grant) == fresh
    live = read_assignment(service, p, old.pursuit_id)
    assert read_assignment(service, p, fresh.pursuit_id) == live
    assert live.assignment.assignment_id == old.pursuit_id
    assert live.assignment.pursuit_id == fresh.pursuit_id
    assert live.assignment.status == "active" and live.assignment.phase == "assess"
    assert live.active_work_id is None
    assert [(run.pursuit_id, run.status) for run in live.earlier_runs] == [
        (old.pursuit_id, "cancelled")
    ]
    assert list_assignments(service, p, goal.goal_id, None).items == (live.assignment,)
    changed_scope = p.model_copy(update={"policy_version": p.policy_version + 1})
    with pytest.raises(PermissionError):
        read_assignment(service, changed_scope, old.pursuit_id)
    assert not list_assignments(service, changed_scope, goal.goal_id, None).items

    paused = service.control_pursuit(
        p,
        live.assignment.pursuit_id,
        command_id="pause-current-from-original-link",
        expected_version=live.assignment.version,
        kind="pause",
    )
    assert read_assignment(service, p, old.pursuit_id).assignment.status == "paused"
    service.control_pursuit(
        p,
        paused.pursuit_id,
        command_id="resume-current-from-original-link",
        expected_version=paused.version,
        kind="resume",
    )
    completed = advance_until(service, p, fresh.pursuit_id, "observe")
    assert completed.status == "active", completed.message
    assert host.work.read(p, completed.work_id).status == "completed"
    observed = read_assignment(service, p, old.pursuit_id)
    assert observed.active_work_id == completed.work_id
    assert [job.request.command_id for job in observed.jobs] == [completed.work_id]
    assert effects.read_text() != "{}"
    retained = service.read_pursuit(p, old.pursuit_id)
    assert retained.status == "cancelled" and retained.allowance == old.allowance
    assert retained.allowance.unsettled == ("cutoff-contact",)
    with host.connect() as c:
        assert c.execute(
            "SELECT count(*) FROM tool_execution.goal_pursuit_events WHERE tenant_id=%s AND pursuit_id=%s AND kind='settled_known'",
            (str(p.tenant_id), old.pursuit_id),
        ).fetchone() == (0,)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


@pytest.mark.parametrize("ack", [(), ("different-contact",)])
def test_unknown_hold_cannot_be_hidden_by_implicit_or_foreign_ack(goal_company, tmp_path, ack):
    _, _, p, _, service, old, effects, grant = stopped_case(goal_company, tmp_path)
    grant["retained_unsettled_requests"] = ack
    with pytest.raises(WorkConflict):
        restart(service, p, old, grant)
    assert service.read_pursuit(p, old.pursuit_id) == old
    assert effects.read_text() == "{}"


def test_retention_does_not_authorize_an_inflight_contact(goal_company, tmp_path):
    _, _, p, _, service, old, effects, grant = stopped_case(goal_company, tmp_path, terminal=False)
    with pytest.raises(WorkConflict):
        restart(service, p, old, grant)
    assert service.read_pursuit(p, old.pursuit_id) == old
    assert effects.read_text() == "{}"


def test_retention_cannot_reopen_a_human_pause(goal_company, tmp_path):
    _, _, p, _, service, old, effects, grant = stopped_case(goal_company, tmp_path)
    paused = service.control_pursuit(
        p, old.pursuit_id, command_id="human-pause", expected_version=old.version, kind="pause"
    )
    with pytest.raises(WorkConflict):
        restart(service, p, paused, grant)
    assert service.read_pursuit(p, old.pursuit_id) == paused
    assert effects.read_text() == "{}"


def test_fresh_capacity_cannot_hide_an_uncertain_tool_effect(goal_company, tmp_path, monkeypatch):
    from pathlib import Path

    _runtime, host, p, goal, service, state, _, effects = install_world(goal_company, tmp_path)
    write = Path.write_text

    def lost_ack(path, data, *a, **k):
        result = write(path, data, *a, **k)
        if path == effects:
            raise ConnectionError("Synthetic write acknowledgement lost after local effect")
        return result

    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", lost_ack)
        stopped = advance_until(service, p, state.pursuit_id, "observe")
    frame = host.work.store.read(p, stopped.work_id)
    assert effects.read_text() != "{}" and any(r.status == "uncertain" for r in frame.results)
    if frame.status not in {"completed", "cancelled", "failed"}:
        host.work.control_response(
            p,
            stopped.work_id,
            command_id="fence-unknown-write",
            expected_version=frame.version,
            kind="cancel",
        )
    if stopped.status != "cancelled":
        stopped = service.control_pursuit(
            p,
            stopped.pursuit_id,
            command_id="stop-unknown-write",
            expected_version=stopped.version,
            kind="cancel",
        )
    grant = dict(
        authorization_id="fresh-does-not-settle-effect",
        predecessor_id=stopped.pursuit_id,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        principal=p,
        allowance=PursuitAllowance(
            model_limit=10, tool_limit=5, deadline=host.clock.now() + timedelta(minutes=10)
        ),
    )
    host.pursuit_restart_authorizer = lambda *a: grant
    with pytest.raises(WorkConflict, match="uncertain effect"):
        restart(service, p, stopped, grant)
