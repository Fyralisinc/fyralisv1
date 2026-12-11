"""A compiled exact readback can finish Work when another model contact cannot start."""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.app import goal_verification_recovery as recovery
from fyralis.execution import WorkFrame, WorkRequest
from fyralis.execution.contracts import CompletionCheck
from fyralis.execution.goal_pursuit import GoalStepBasis, GoalVerificationContinuation
from fyralis.execution.runner import WorkRunner
from fyralis.foundation import PrincipalContext, PrincipalId, PursuitDispatchDenied
from fyralis.foundation.pursuit_allowance import PursuitAllowance
from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
from fyralis.tools import ToolInvocation, ToolRejected
from tests.product import test_goal_work_recovery_journey as journey


def test_compiled_exact_readback_continues_after_worker_restart_without_model_contact(
    connection_factory,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
):
    reserve_model = WorkRunner.reserve_model

    def model_window_closed(self, principal, frame):
        if any(
            result.tool == journey.POST and result.status == "completed" for result in frame.results
        ):
            raise PursuitDispatchDenied(
                "Pursuit has insufficient time for a complete contact window",
                reason="deadline",
            )
        return reserve_model(self, principal, frame)

    monkeypatch.setattr(WorkRunner, "reserve_model", model_window_closed)
    journey.test_goal_ask_recovers_and_verifies_on_original_assignment(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        monkeypatch,
        "native-worker-restart",
    )
    proof = json.loads((tmp_path / "journey-proof.json").read_text())
    assert proof["readback_command"].startswith("verification:")


def test_native_read_revalidates_saved_route_and_usage_hold(tenant, instant, monkeypatch):
    """Exercise scheduling and reservation replay independently of exact proof selection."""
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reader"),
        policy_version=1,
    )
    frame = WorkFrame(
        status="running",
        request=WorkRequest(
            command_id="work-exact-read",
            goal_id="goal",
            goal_version="version",
            goal_next_run_id="next",
            goal_step=GoalStepBasis(
                pursuit_id="pursuit",
                goal_id="goal",
                goal_version="version",
                assessment_id="assessment",
                next_run_id="next",
                proposal_digest="draft",
            ),
            outcome="Verify the saved comment",
            checks=(
                CompletionCheck(
                    key="verified",
                    description="Independent exact read",
                    tool=journey.READBACK,
                    resource_ids=frozenset({"issue"}),
                    pointer="/verified",
                    equals_json="true",
                    exact_write=journey.WORK_PROOF_COMMENT_PROFILE.exact_write,
                ),
            ),
            tools=(journey.POST, journey.READBACK),
            max_model_calls=5,
            max_tool_calls=2,
            deadline=instant + timedelta(minutes=1),
        ),
    )
    invocation = ToolInvocation(
        command_id="verification:exact",
        tool=journey.READBACK,
        arguments_json='{"comment_id":"123","resource_id":"issue"}',
    )
    proof = GoalVerificationContinuation(
        work_id=frame.request.command_id,
        work_version=frame.version,
        approved_command_id="posted",
        decision_id="approval",
        step_key="verify",
        invocation=invocation,
    )
    monkeypatch.setattr(recovery, "select_verification", Mock(return_value=proof))
    runner = SimpleNamespace(require_retry_ready=Mock(), require_readback_capacity=Mock())
    allowance = PursuitAllowance(model_limit=1, tool_limit=1, deadline=frame.request.deadline)
    state = SimpleNamespace(
        status="active",
        phase="execute",
        work_id=frame.request.command_id,
        step=frame.request.goal_step,
        allowance=allowance,
    )
    service = SimpleNamespace(
        host=SimpleNamespace(work=SimpleNamespace(runner=runner)),
        pursuits=SimpleNamespace(read=lambda *_: state),
    )
    charge = Mock(side_effect=AssertionError("The scheduler must not dispatch or charge"))
    with pursuit_dispatch(PursuitDispatch("pursuit", charge, charge, lambda: allowance, True)):
        reserved = recovery.compiled_verification(service, principal, frame)
        assert reserved is not None and reserved.pending == invocation and reserved.tool_calls == 1
        saved = WorkFrame.model_validate_json(reserved.model_dump_json())
        assert recovery.compiled_verification(service, principal, saved) == saved
        with pytest.raises(ToolRejected, match="Refresh the current approval"):
            moved = saved.model_copy(
                update={
                    "pending": invocation.model_copy(update={"arguments_json": "{}"}),
                }
            )
            recovery.compiled_verification(service, principal, moved)
        held = allowance.model_copy(update={"model_calls": 1, "unsettled": ("unknown-call",)})
        state.allowance = held
        for current in (frame, saved):
            with pytest.raises(PursuitDispatchDenied) as denied:
                recovery.compiled_verification(service, principal, current)
            assert denied.value.reason == "unsettled"
        assert state.allowance == held
        runner.require_readback_capacity.assert_called_once_with(principal, frame, (invocation,))
        state.allowance = held.model_copy(update={"unsettled": ()})
        state.status = "paused"
        with pytest.raises(PursuitDispatchDenied) as denied:
            recovery.compiled_verification(service, principal, saved)
        assert denied.value.reason == "stopped"
        state.status = "active"
        runner.require_readback_capacity.side_effect = ToolRejected(
            "verification_allowance",
            "No capacity for the exact read",
        )
        with pytest.raises(PursuitDispatchDenied) as denied:
            recovery.compiled_verification(service, principal, frame)
        assert denied.value.reason == "tool_limit"
    charge.assert_not_called()
