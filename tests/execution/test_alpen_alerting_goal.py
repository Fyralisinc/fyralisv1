"""Focused native acceptance for the actual local Go incident and ordinary Goal loop."""

import json
import os
from pathlib import Path

import pytest

from scripts.goal_work_trial import TrialStopped, run_trial
from tests.support.alpen_alerting import PATCH, Patch, install


@pytest.mark.parametrize("code", ["ErrNetworkMethodIgnored", "DifferentValidDiagnostic"])
def test_rpc_log_acceptance_checks_diagnostics_independently_of_go_type_name(code):
    from tests.support.alpen_rpc_probe import concise_explanations

    access = {"message": "received http request", "level": "info"}
    diagnostic = {"message": "method is unsupported by these upstreams", "code": code}
    raw = "\n".join(json.dumps(row) for row in (access, diagnostic)).encode()
    assert concise_explanations(raw) == [diagnostic]
    assert len(concise_explanations(raw + b"\n" + json.dumps(diagnostic).encode())) == 2
    assert concise_explanations(json.dumps(access).encode()) == []


def test_unsuccessful_patch_approval_restart_repair_and_goal_closure(
    connection_factory, tmp_path, tenant
):
    assets = Path(os.environ["FYRALIS_ALPEN_TEST_ASSETS"])
    env = install(connection_factory, tmp_path / "case", tenant, assets)
    runtime, host, p, goal, service, state, world, approver, seed = env
    checkpoint = tmp_path / "trial"
    approvals = []

    def exact_approval(kind, item):
        if kind != "company_decision":
            return False
        current = service.read_pursuit(p, state.pursuit_id)
        frame = host.work.read(p, current.work_id)
        assert frame.request.goal_id == goal.goal_id
        assert frame.wait.native_decision_id == item.decision_id
        assert frame.pending.tool == PATCH
        args = Patch.model_validate_json(frame.pending.arguments_json)
        world.validate_patch(args)
        approvals.append(item.decision_id)
        return None  # The shared driver commits this exact decision as the scoped approver.

    with pytest.raises(TrialStopped, match="Intentional checkpoint after exact synthetic approval"):
        run_trial(
            env, checkpoint, write_tool=PATCH, participant=exact_approval, stop_after_approval=True
        )
    assert not world.effects(), "An approved intent must still precede its actual write"
    saved = service.read_pursuit(p, state.pursuit_id)
    original_world = world.path.read_bytes()
    restored = install(
        connection_factory,
        world.root,
        tenant,
        assets,
        reopen={
            "seed": seed,
            "bob": approver,
            "goal_id": goal.goal_id,
            "pursuit_id": state.pursuit_id,
        },
    )
    assert restored[4].read_pursuit(p, state.pursuit_id).allowance == saved.allowance
    assert restored[6].path.read_bytes() == original_world
    env = restored
    runtime, host, p, goal, service, state, world, *_ = env
    result = run_trial(
        env, checkpoint, write_tool=PATCH, participant=exact_approval, resume_authorized=True
    )
    assert result["metrics"] == [1, 1, 0]  # Fixed acceptance result, not a made-up business rate.
    assert result["approvals"] == 2 and len(set(approvals)) == 2
    assert result["cold_read"] and world.measure() == (0, 1)
    assert len(world.effects()) == 2
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert service.read_pursuit(p, state.pursuit_id).status == "achieved"
    measurements = sorted(world.replay.output.glob("check-*-measurement.json"))
    values = [json.loads(path.read_text()) for path in measurements]
    assert len(values) == 2 and sum(v["goal_met"] for v in values) == 1
    assert all(v["build_ok"] for v in values)
    # A partial correction need only fail an acceptance condition. Grafana can
    # deliver before Loki flush/query timing exposes the remaining flood; duplicate
    # logging independently keeps this same first intervention unsuccessful.
    assert any(not v["goal_met"] and not v["rpc_ok"] and v["log_bytes"] > 512 for v in values)
    assert any(v["alert_delivered"] and v["rpc_ok"] and v["query_status"] == 200 for v in values)
