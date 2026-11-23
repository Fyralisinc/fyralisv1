"""Host lifetime and durable denial diagnostics; no models or external accounts."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from fyralis.foundation import PursuitDispatchDenied
from scripts.goal_work_trial_host import AwakeTrialHost


@pytest.fixture
def host(tmp_path, monkeypatch):
    class Process:
        pid = 43210
        result = None

        def poll(self):
            return self.result

        def terminate(self):
            self.result = -15

        def wait(self, timeout):
            assert timeout == 2
            return self.result

    process = Process()
    environment = {"power": "AC Power", "owned": True, "other": True}
    commands = []

    def popen(command, **kwargs):
        commands.append(command)
        return process

    def run(command, **kwargs):
        environment.setdefault("probes", []).append(command[-1])
        if command[-1] == "batt":
            text = environment["power"]
        else:
            text = "pid 43210(caffeinate) PreventSystemSleep\n" if environment["owned"] else ""
            text += "pid 123(caffeinate) unrelated\n" if environment["other"] else ""
        return SimpleNamespace(stdout=text)

    monkeypatch.setattr("scripts.goal_work_trial_host.subprocess.Popen", popen)
    monkeypatch.setattr("scripts.goal_work_trial_host.subprocess.run", run)
    return AwakeTrialHost(tmp_path / "host.json"), process, environment, commands


def test_owned_host_survives_unrelated_expiry_and_threaded_continuation(host):
    guard, process, env, commands = host
    with guard:
        assert commands == [["/usr/bin/caffeinate", "-ims", "-w", str(os.getpid())]]
        guard.require()  # Initial Next provider turn.
        env["other"] = False  # Old global assertion expires after Search.
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: guard.require(), range(2)))
        assert process.poll() is None
    receipt = json.loads(guard.receipt.read_text())
    assert process.poll() == -15 and receipt["status"] == "closed"
    assert receipt["failure"] is None


@pytest.mark.parametrize(
    "fault,category",
    [
        ("died", "owned_awake_helper_stopped"),
        ("assertion", "owned_awake_assertion_missing"),
    ],
)
def test_owned_host_denial_is_durable_and_not_masked_by_other_assertions(host, fault, category):
    guard, process, env, _ = host
    with pytest.raises(PursuitDispatchDenied) as caught:
        with guard:
            if fault == "died":
                process.result = 0
            else:
                env["owned"] = False
            guard.require()
    assert caught.value.error_code == "pursuit_stopped"
    receipt = json.loads(guard.receipt.read_text())
    assert receipt["status"] == "closed" and receipt["failure"]["category"] == category
    assert receipt["failure"]["message"] == str(caught.value)
    with pytest.raises(PursuitDispatchDenied):
        guard.require()
    assert json.loads(guard.receipt.read_text())["failure"] == receipt["failure"]


def test_failed_host_start_is_recorded_before_execution(host, monkeypatch):
    guard, _, _, _ = host

    def missing(*a, **k):
        raise FileNotFoundError("no helper")

    monkeypatch.setattr("scripts.goal_work_trial_host.subprocess.Popen", missing)
    with pytest.raises(PursuitDispatchDenied, match="Cannot start"):
        with guard:
            pytest.fail("Must not dispatch")
    receipt = json.loads(guard.receipt.read_text())
    assert receipt["status"] == "closed"
    assert receipt["failure"]["category"] == "awake_helper_start_failed"


def test_closed_trial_host_is_not_reused(host):
    guard, _, _, _ = host
    with guard:
        pass
    with pytest.raises(PursuitDispatchDenied, match="cannot be reopened"):
        with guard:
            pytest.fail("No implicit continuation")


def test_unrelated_helper_cannot_admit_a_trial_without_its_own_assertion(host, monkeypatch):
    guard, process, env, _ = host
    env["owned"] = False
    monkeypatch.setattr("scripts.goal_work_trial_host.time.sleep", lambda _: None)
    with pytest.raises(PursuitDispatchDenied, match="did not register"):
        with guard:
            pytest.fail("Unrelated global assertions must not admit this host")
    assert process.poll() == -15
    assert (
        json.loads(guard.receipt.read_text())["failure"]["category"]
        == "owned_awake_assertion_missing"
    )


def test_failed_assertion_probe_is_an_identified_dispatch_denial(host, monkeypatch):
    guard, _, _, _ = host

    def failed(*a, **k):
        raise OSError("Cannot query host")

    monkeypatch.setattr("scripts.goal_work_trial_host.subprocess.run", failed)
    with pytest.raises(PursuitDispatchDenied, match="Cannot inspect"):
        with guard:
            pytest.fail("Probe failure must stop before dispatch")
    assert json.loads(guard.receipt.read_text())["failure"]["category"] == "host_probe_failed"


@pytest.mark.parametrize("battery_at_start", [True, False])
def test_owned_host_allows_battery_start_and_power_changes(host, battery_at_start):
    guard, process, env, _ = host
    if battery_at_start:
        env["power"] = "Battery Power"
    with guard:
        env["power"] = "Battery Power"
        guard.require()
        env["power"] = "AC Power"
        guard.require()
        assert process.poll() is None
    assert json.loads(guard.receipt.read_text())["failure"] is None
    assert "batt" not in env["probes"]
