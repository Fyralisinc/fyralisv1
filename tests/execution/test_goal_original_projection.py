"""Original membership must not hydrate the complete accumulated Next per original."""

import pytest

from fyralis.answering import GoalNextConflict
from fyralis.foundation import PrincipalId
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def selected(goal_company, tmp_path):
    env = install_world(goal_company, tmp_path)
    runtime, host, p, goal, service, state, *_ = env
    state = advance_until(service, p, state.pursuit_id, "handoff")
    assert state.status == "active"
    return runtime, host, p, goal, service, state


def test_original_membership_uses_narrow_projection_but_rechecks_source_access(
    goal_company, tmp_path, monkeypatch
):
    runtime, host, p, _goal, service, state = selected(goal_company, tmp_path)
    expected = service.step_originals(p, state.next_run_id)
    assert expected

    def no_full_payload(*a, **k):
        raise AssertionError("Original membership reloaded the full Next payload")

    monkeypatch.setattr(runtime.goal_next._store, "get", no_full_payload)
    actual = service.step_originals(p, state.next_run_id)
    assert actual == expected
    item = service.original_input(state.next_run_id, actual[0])
    assert service.authorize_original_input(p, item)
    foreign = p.model_copy(update={"principal_id": PrincipalId("other-operator")})
    assert not service.authorize_original_input(foreign, item)
    with host.connect() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked']::text[] WHERE tenant_id=%s AND evidence_id=%s",
            (str(p.tenant_id), item.reference),
        )
    assert not service.authorize_original_input(p, item)


@pytest.mark.parametrize("field", ["proposal_digest", "request_digest"])
def test_projection_retains_published_request_and_proposal_integrity(goal_company, tmp_path, field):
    from psycopg import sql

    _, host, p, _, service, state = selected(goal_company, tmp_path)
    with host.connect() as c:
        c.execute(
            sql.SQL(
                "UPDATE semantic_runs.goal_next_runs SET {}=%s WHERE tenant_id=%s AND run_id=%s"
            ).format(sql.Identifier(field)),
            ("tampered", str(p.tenant_id), state.next_run_id),
        )
    with pytest.raises((GoalNextConflict, PermissionError)):
        service.step_originals(p, state.next_run_id)


def test_historical_next_checks_saved_custody_once_without_grading_currentness(
    goal_company, tmp_path, monkeypatch
):
    runtime, _, p, _, service, state = selected(goal_company, tmp_path)
    calls = []
    original = runtime.goal_next.reauthorize

    def checked(*a, current):
        calls.append(current)
        return original(*a, current=current)

    monkeypatch.setattr(runtime.goal_next, "reauthorize", checked)
    visible, action = service._next(p, state, current=False)
    assert visible.status == "completed" and action is not None
    assert calls == [False]
