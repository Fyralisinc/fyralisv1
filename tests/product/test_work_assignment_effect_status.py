"""Keep own Work progress visible when tool details require renewed access."""

import json

import pytest

from fyralis.foundation import PrincipalId
from fyralis.tools import ToolRejected
from tests.product.test_goal_work_recovery_journey import (
    COMMENT,
    POST,
    BrowserRoutes,
)
from tests.product.test_goal_work_recovery_journey import (
    test_goal_ask_recovers_and_verifies_on_original_assignment as run_journey,
)


def test_original_work_link_keeps_confirmed_effect_without_disclosing_saved_result(
    connection_factory,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
):
    checkpoints = []

    def observe(point, runtime, policies, goal, conversation_id, assignment_id):
        if point not in {"approval", "approved", "interrupted", "achieved"}:
            return
        checkpoints.append(point)
        operator = BrowserRoutes(runtime, policies[0], tmp_path)
        path = f"/api/work/assignments/{assignment_id}"
        if point != "interrupted":
            assert not operator.request("GET", path).get("saved_change_awaiting_check")
            return

        p = policies[0].principal
        host = runtime.work_installation
        state = host.goal_completion.read_pursuit(p, assignment_id)
        frame = host.work.read_saved(p, state.work_id)
        (write,) = [result for result in frame.results if result.tool == POST]
        assert write.status == "completed" and not frame.verified_checks
        original_grant = host.authority.grant(p, POST)
        approved = operator.request("GET", path)
        assert approved["active_work_id"] == state.work_id
        assert COMMENT in json.dumps(approved, ensure_ascii=False)
        for restricted_grant in (
            original_grant.model_copy(update={"valid_until": host.clock.now()}),
            original_grant.model_copy(update={"revoked": True}),
        ):
            host.authority.put_grant(p, restricted_grant, expected=original_grant)
            try:
                with pytest.raises((PermissionError, ToolRejected)):
                    host.work.read_saved(p, state.work_id)
                hidden = operator.request("GET", path)
                assert hidden["assignment"]["assignment_id"] == assignment_id
                assert hidden["assignment"]["status"] == "needs_attention"
                assert hidden["active_work_id"] is None
                assert not hidden.get("can_resume_verification")
                assert hidden["decision_id"] is None
                assert not hidden.get("completion_approval")
                assert COMMENT not in json.dumps(hidden, ensure_ascii=False)
                assert write.command_id not in json.dumps(hidden)
                assert hidden["saved_change_awaiting_check"] is True
                assert hidden["baseline"] is not None and hidden["observation"] is None
                assert "independent" in hidden["blocker"]["resolution"]
                assert host.goal_completion.read_pursuit(p, assignment_id) == state
                assert host.work.store.read(p, state.work_id) == frame
            finally:
                host.authority.put_grant(p, original_grant, expected=restricted_grant)
        outsider = BrowserRoutes(
            runtime,
            policies[0].model_copy(
                update={
                    "principal": p.model_copy(
                        update={"principal_id": PrincipalId("other-operator")}
                    ),
                }
            ),
            tmp_path,
        )
        outsider.request("GET", path, status=403)
        operator.headers = ()
        operator.request("GET", path, status=401)

    run_journey(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        monkeypatch,
        "product-resume-lost-ack",
        observe_assignment=observe,
    )
    assert checkpoints == ["approval", "approved", "interrupted", "achieved"]
