"""Capacity denials retain their native reason across semantic and Work boundaries."""

from dataclasses import replace
from datetime import timedelta

import pytest

from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import install_world


def test_next_capacity_denial_is_not_a_stale_plan_and_spends_nothing_more(goal_company, tmp_path):
    def capped(runtime, host, p, goal, service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda principal, command: replace(
            authority(principal, command), max_model_calls=1
        )

    _, _, p, _, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=capped
    )
    assessed = service.advance_pursuit(p, state.pursuit_id)
    assert assessed.status == "active" and assessed.phase == "select", assessed.message
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention"
    assert stopped.failure.kind == "capacity" and stopped.failure.recovery is None
    assert stopped.allowance.model_calls == stopped.allowance.model_limit == 1
    assert not stopped.allowance.unsettled and len(model.requests) == 1
    assert effects.read_text() == "{}"
    assert service.advance_pursuit(p, state.pursuit_id) == stopped


def test_assessment_capacity_denial_survives_normalized_answer_failure(goal_company, tmp_path):
    def capped(runtime, host, p, goal, service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda principal, command: replace(
            authority(principal, command), max_model_calls=0
        )

    _, _, p, _, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=capped
    )
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention", stopped.message
    assert stopped.failure.kind == "capacity" and stopped.failure.recovery is None
    assert stopped.wait_reason == "pursuit_model_limit"
    assert stopped.allowance.model_calls == 0 and not model.requests
    assert effects.read_text() == "{}"


@pytest.mark.parametrize(
    "phase,pause_wins", [("select", False), ("execute", False), ("execute", True)]
)
def test_known_host_cap_reaches_original_work_without_another_contact(
    goal_company, tmp_path, monkeypatch, phase, pause_wins
):
    from scripts.serve_company_preview import AskCalls
    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.support.goal_work_loop import advance_until

    _, host, p, _, service, start, model, effects = install_world(goal_company, tmp_path)
    current = advance_until(service, p, start.pursuit_id, phase)
    assert current.status == "active", current.message
    calls = AskCalls(tmp_path / "bounded-host", calls=1)
    try:
        calls.pursuit_gate = lambda: None
        contact = calls.reserve_http(b'{"model":"simulated","input":"an earlier Ask contact"}')
        calls.finish_http(contact, b'{"usage":{"input_tokens":7,"output_tokens":1}}', 200, None)
        before = calls.budget.snapshot()
        service.provider_free = False

        def gate():
            if pause_wins:
                service.control_pursuit(
                    p,
                    current.pursuit_id,
                    command_id="pause-before-host-denies",
                    expected_version=current.version,
                    kind="pause",
                )
            calls.check_pursuit_contact()

        service.require_live_gate = gate

        def unreachable(*_):
            pytest.fail("The closed host allowance cannot dispatch another model contact")

        monkeypatch.setattr(model, "next", unreachable)
        monkeypatch.setattr(model, "deliberate", unreachable)
        if phase == "select":
            service.advance_pursuit(p, start.pursuit_id)
        else:
            worker = host.worker(principal=lambda *_: p)
            for _ in range(3):
                worker.run_once(limit=8)
        stopped = service.read_pursuit(p, start.pursuit_id)
        detail = read_assignment(service, p, start.pursuit_id)
        if pause_wins:
            assert stopped.status == detail.assignment.status == "paused"
            assert stopped.paused_from_status == "active" and stopped.failure is None
        else:
            assert stopped.status == detail.assignment.status == "needs_attention"
            assert detail.assignment.wait_reason == "pursuit_model_limit"
            assert stopped.failure.kind == "capacity" and stopped.failure.recovery is None
        assert stopped.allowance == current.allowance and calls.budget.snapshot() == before
        assert effects.read_text() == "{}"
        if phase == "execute":
            assert detail.jobs[-1].status == "needs_attention"
            assert detail.jobs[-1].pending is None
    finally:
        calls.close()


def test_work_at_model_cap_dispatches_reserved_tool_then_stops_before_another_contact(
    goal_company, tmp_path
):
    from tests.support.goal_work_loop import advance_until

    def capped(runtime, host, p, goal, service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda principal, command: replace(
            authority(principal, command), max_model_calls=5
        )

    _, host, p, _, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=capped
    )
    state = advance_until(service, p, state.pursuit_id, "execute")
    assert state.status == "active", state.message
    worker = host.worker(principal=lambda *args: p)
    worker.run_once(limit=8)  # Plan.
    worker.run_once(limit=8)  # Final model slot chooses the effect, then tool dispatches.
    at_cap = service.read_pursuit(p, state.pursuit_id)
    assert at_cap.status == "active"
    assert at_cap.allowance.model_calls == at_cap.allowance.model_limit == 5
    assert at_cap.allowance.tool_calls == 1 and effects.read_text() != "{}"
    frame = host.work.read(p, state.work_id)
    assert frame.results[-1].status == "completed"
    before = effects.read_bytes()
    decisions = len(model.decisions)
    worker.run_once(limit=8)
    stopped = service.read_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.failure.kind == "capacity"
    assert stopped.wait_reason == "pursuit_model_limit"
    assert len(model.decisions) == decisions and stopped.allowance.model_calls == 5
    assert effects.read_bytes() == before
    worker.run_once(limit=8)
    assert service.read_pursuit(p, state.pursuit_id).allowance == stopped.allowance
    assert effects.read_bytes() == before


def test_native_unknown_usage_and_stopped_state_keep_distinct_denial_reasons(goal_company):
    from fyralis.execution.goal_pursuit_store import PursuitStopped
    from tests.execution.test_goal_pursuit import start

    _, _, p, _, service, *_ = goal_company
    state = start(goal_company, calls=1)
    service.pursuits.reserve(p, state.pursuit_id, "known", "model")
    with pytest.raises(PursuitStopped) as unknown:
        service.pursuits.reserve(p, state.pursuit_id, "blocked-unknown", "model")
    assert unknown.value.reason == "unsettled"
    current = service.read_pursuit(p, state.pursuit_id)
    assert current.allowance.unsettled == ("known",)
    assert current.allowance.model_calls == 1
    service.pursuits.settle(p, state.pursuit_id, "known", known=True)
    with pytest.raises(PursuitStopped) as stopped:
        service.pursuits.reserve(p, state.pursuit_id, "blocked-stopped", "model")
    assert stopped.value.reason == "stopped"
    assert not service.read_pursuit(p, state.pursuit_id).allowance.unsettled


@pytest.mark.parametrize("kind", ["model", "tool"])
def test_native_deadline_blocks_new_dispatch_without_charging(goal_company, kind):
    from fyralis.execution.goal_pursuit_store import PursuitStopped
    from fyralis.foundation import FrozenClock
    from tests.execution.test_goal_pursuit import start

    _, _, p, _, service, *_ = goal_company
    state = start(goal_company)
    service.pursuits.clock = FrozenClock(state.allowance.deadline + timedelta(seconds=1))
    with pytest.raises(PursuitStopped) as expired:
        service.pursuits.reserve(p, state.pursuit_id, "late-dispatch", kind)
    assert expired.value.reason == "deadline"
    current = service.pursuits.read(p, state.pursuit_id)
    assert current.failure.kind == "capacity"
    assert current.allowance.model_calls == current.allowance.tool_calls == 0


def test_native_tool_limit_does_not_become_unknown_model_usage(goal_company):
    from fyralis.execution.goal_pursuit_store import PursuitStopped
    from tests.execution.test_goal_pursuit import start

    _, host, p, _, service, *_ = goal_company
    authority = host.preparation.host_authority
    host.preparation.host_authority = lambda principal, command: replace(
        authority(principal, command), max_tool_calls=1
    )
    state = start(goal_company)
    service.pursuits.reserve(p, state.pursuit_id, "first-tool", "tool")
    replayed = service.pursuits.reserve(p, state.pursuit_id, "first-tool", "tool")
    assert replayed.allowance.tool_calls == 1
    with pytest.raises(PursuitStopped) as exhausted:
        service.pursuits.reserve(p, state.pursuit_id, "second-tool", "tool")
    assert exhausted.value.reason == "tool_limit"
    current = service.read_pursuit(p, state.pursuit_id)
    assert current.failure.kind == "capacity"
    assert current.allowance.tool_calls == 1 and not current.allowance.unsettled


def test_reply_poll_uses_remaining_pursuit_capacity_and_cannot_replay(goal_company, tmp_path):
    from tests.support.goal_work_loop import advance_until

    def capped(runtime, host, p, goal, service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda principal, command: replace(
            authority(principal, command), max_tool_calls=2
        )

    _, host, p, _, service, state, _, _ = install_world(goal_company, tmp_path, before_start=capped)
    state = advance_until(service, p, state.pursuit_id, "execute")
    assert state.step and state.work_id and state.status == "active", state.message
    store = service.pursuits
    store.reserve(p, state.pursuit_id, "previous-step-tool", "tool")
    with store.claim(p, state.pursuit_id) as claim:
        waiting = store.change(
            p,
            state.pursuit_id,
            claim,
            "external-wait",
            "work_wait",
            {"status": "waiting", "wait_reason": "work"},
        )
    assert waiting.allowance.tool_calls == 1
    with host.connect() as conn:
        assert not store.reserve_reply_poll(conn, p, state.step, "old-work", "bad-poll")
        assert store.reserve_reply_poll(conn, p, state.step, state.work_id, "first-poll")
        assert not store.reserve_reply_poll(conn, p, state.step, state.work_id, "first-poll")
    with host.connect() as conn:
        assert not store.reserve_reply_poll(conn, p, state.step, state.work_id, "second-poll")
    stopped = store.read(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.failure.kind == "capacity"
    assert stopped.wait_reason == "pursuit_tool_limit"
    assert stopped.allowance.tool_calls == stopped.allowance.tool_limit == 2
    assert store.receipt(p, state.pursuit_id, "first-poll", "reserved") == {"kind": "tool"}
    assert store.receipt(p, state.pursuit_id, "second-poll", "reserved") is None


@pytest.mark.parametrize("boundary", ["pause", "deadline"])
def test_reserved_tool_identity_does_not_bypass_pause_or_deadline(goal_company, boundary):
    from fyralis.execution.goal_pursuit_store import PursuitStopped
    from fyralis.foundation import FrozenClock
    from fyralis.providers.pursuit_dispatch import model_call, reserve_tool
    from tests.execution.test_goal_pursuit import start

    _, _, p, _, service, *_ = goal_company
    state = start(goal_company, calls=1)
    with service.dispatch_scope(p, state.pursuit_id):
        reserve_tool("reserved-tool")
        model_call(lambda: None)
        reserve_tool("reserved-tool")  # A model cap alone does not revoke this tool identity.
    current = service.read_pursuit(p, state.pursuit_id)
    assert current.allowance.model_calls == current.allowance.model_limit == 1
    assert current.allowance.tool_calls == 1
    if boundary == "pause":
        current = service.control_pursuit(
            p,
            state.pursuit_id,
            command_id="pause-before-replay",
            expected_version=current.version,
            kind="pause",
        )
    else:
        service.pursuits.clock = FrozenClock(state.allowance.deadline + timedelta(seconds=1))
    with service.dispatch_scope(p, state.pursuit_id), pytest.raises(PursuitStopped) as denied:
        reserve_tool("reserved-tool")
    assert denied.value.reason == ("stopped" if boundary == "pause" else "deadline")
    after = service.read_pursuit(p, state.pursuit_id)
    assert after.allowance == current.allowance
    if boundary == "pause":
        assert after == current  # The denial never reopens or mutates the human pause.


@pytest.mark.parametrize("threaded", [False, True])
def test_multi_contact_phase_retains_owned_claim_without_extending_allowance(
    goal_company, threaded
):
    from fyralis.execution import WorkConflict
    from fyralis.foundation import FrozenClock
    from fyralis.providers.pursuit_dispatch import model_call
    from tests.execution.test_goal_pursuit import start

    _, host, p, _, service, *_ = goal_company
    state = start(goal_company, calls=4)
    clock = FrozenClock(host.clock.now())
    origin = clock.now()
    service.pursuits.clock = host.clock = clock
    with service.pursuits.claim(p, state.pursuit_id) as token:
        with service.dispatch_scope(p, state.pursuit_id):
            for _ in range(2):
                model_call(lambda: setattr(clock, "_instant", clock.now() + timedelta(seconds=110)))
            if threaded:
                from concurrent.futures import ThreadPoolExecutor

                from fyralis.providers.pursuit_dispatch import current_dispatch

                meter = current_dispatch()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(meter.reserve, "thread-contact", "model").result()
                clock._instant += timedelta(seconds=110)
                meter.settle("thread-contact", known=True)
            else:
                model_call(lambda: setattr(clock, "_instant", clock.now() + timedelta(seconds=110)))
        assert (clock.now() - origin).total_seconds() == 330
        completed = service.pursuits.change(
            p,
            state.pursuit_id,
            token,
            "phase-finished",
            "phase",
            {"message": "Three bounded contacts settled"},
        )
        with (
            pytest.raises(WorkConflict, match="already advancing"),
            service.pursuits.claim(p, state.pursuit_id),
        ):
            pass
    assert completed.allowance.model_calls == 3 and not completed.allowance.unsettled
    assert completed.allowance.deadline == state.allowance.deadline
    assert completed.allowance.model_limit == state.allowance.model_limit
    assert service.read_pursuit(p, state.pursuit_id) == completed


def test_expired_or_replaced_claim_cannot_dispatch_or_revive(goal_company):
    from fyralis.execution import WorkConflict
    from fyralis.foundation import FrozenClock
    from fyralis.providers.pursuit_dispatch import current_dispatch
    from tests.execution.test_goal_pursuit import start

    _, host, p, _, service, *_ = goal_company
    state = start(goal_company, calls=4)
    clock = FrozenClock(host.clock.now())
    service.pursuits.clock = host.clock = clock
    with service.pursuits.claim(p, state.pursuit_id):
        with service.dispatch_scope(p, state.pursuit_id):
            old = current_dispatch()
        clock._instant += timedelta(seconds=301)
        with pytest.raises(WorkConflict, match="lease expired or changed"):
            old.reserve("expired-owner", "model")
        with service.pursuits.claim(p, state.pursuit_id) as replacement:
            with pytest.raises(WorkConflict, match="lease expired or changed"):
                old.reserve("replaced-owner", "model")
            service.pursuits.change(
                p, state.pursuit_id, replacement, "new-owner", "phase", {"message": "Current owner"}
            )
    after = service.read_pursuit(p, state.pursuit_id)
    assert after.allowance == state.allowance and after.message == "Current owner"


@pytest.mark.parametrize("boundary", ["pause", "deadline", "unsettled"])
def test_stopped_owned_claim_does_not_renew_or_dispatch(goal_company, boundary):
    from fyralis.execution import WorkConflict
    from fyralis.execution.goal_pursuit_store import PursuitStopped
    from fyralis.foundation import FrozenClock
    from fyralis.providers.pursuit_dispatch import current_dispatch
    from tests.execution.test_goal_pursuit import start

    _, host, p, _, service, *_ = goal_company
    state = start(goal_company, calls=4)
    clock = FrozenClock(host.clock.now())
    service.pursuits.clock = host.clock = clock
    with service.pursuits.claim(p, state.pursuit_id):
        with service.dispatch_scope(p, state.pursuit_id):
            meter = current_dispatch()
        if boundary == "pause":
            service.control_pursuit(
                p,
                state.pursuit_id,
                command_id="owned-pause",
                expected_version=state.version,
                kind="pause",
            )
        elif boundary == "unsettled":
            service.pursuits.reserve(p, state.pursuit_id, "unknown", "model")
        else:
            clock._instant = state.allowance.deadline
        if boundary != "deadline":
            clock._instant += timedelta(seconds=110)
        with host.connect() as c:
            before = c.execute(
                "SELECT lease_until FROM tool_execution.goal_pursuits WHERE pursuit_id=%s",
                (state.pursuit_id,),
            ).fetchone()
        with pytest.raises((PursuitStopped, WorkConflict)):
            meter.reserve("must-not-dispatch", "model")
        with host.connect() as c:
            after = c.execute(
                "SELECT lease_until FROM tool_execution.goal_pursuits WHERE pursuit_id=%s",
                (state.pursuit_id,),
            ).fetchone()
        assert before == after
    current = service.read_pursuit(p, state.pursuit_id)
    assert current.allowance.model_calls == (1 if boundary == "unsettled" else 0)
    assert current.allowance.unsettled == (("unknown",) if boundary == "unsettled" else ())


def test_oversized_required_history_is_capacity_not_replanning(goal_company, tmp_path, monkeypatch):
    from fyralis.foundation.goal_limits import GoalInputCapacity
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, goal, service, state, model, effects = install_world(goal_company, tmp_path)
    originals = tuple(
        commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="native-capacity",
            item=str(i),
            content=f"Original observation {i}",
        )
        for i in range(32)
    )
    recovered = state.model_copy(
        update={"required_source_ids": tuple(e.evidence_id for e in originals)}
    )
    # A recovered producer may carry a longer archive; inspect it without rewriting custody.
    monkeypatch.setattr(service.pursuits, "find", lambda *a: recovered)
    before = service.read_pursuit(p, state.pursuit_id)
    with pytest.raises(GoalInputCapacity, match="mandatory originals"):
        service.assessment_context(p, goal.goal_id, goal.version_id)
    after = service.advance_pursuit(p, state.pursuit_id)
    assert after.status == "needs_attention" and after.failure.kind == "capacity"
    assert after.failure.recovery is None and after.wait_reason == "input_incomplete"
    assert after.allowance == before.allowance and not model.requests
    assert effects.read_text() == "{}"
    assert service.advance_pursuit(p, state.pursuit_id) == after
    assert all(runtime.evidence.get(p.tenant_id, e.evidence_id, p) == e for e in originals)
    # Explicit native source correction retains every original and permits assessment.
    monkeypatch.undo()
    measured = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="corrected-business-original",
        item="measured",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        after.pursuit_id,
        command_id="bounded-current-source-set",
        evidence_ids=(measured.evidence_id,),
    )
    held = service.read_pursuit(p, after.pursuit_id)
    current = service.assessment_context(p, goal.goal_id, goal.version_id)
    assert current and measured.evidence_id in current.required_evidence_ids
    assert held.allowance == before.allowance and held.status == "needs_attention"
    assert all(runtime.evidence.get(p.tenant_id, e.evidence_id, p) == e for e in originals)
    service.control_pursuit(
        p,
        held.pursuit_id,
        command_id="explicit-capacity-resume",
        expected_version=held.version,
        kind="resume",
    )
    assessed = service.advance_pursuit(p, held.pursuit_id)
    assert assessed.status == "active" and assessed.phase == "close", assessed.message
    closed = service.advance_pursuit(p, held.pursuit_id)
    assert (
        closed.status == "achieved"
        and runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    )
    from types import SimpleNamespace

    from scripts.goal_work_trial import _cold_read

    assert _cold_read(
        (runtime, host, p, goal, service, state, SimpleNamespace(path=effects), None, None),
        tmp_path,
    )
