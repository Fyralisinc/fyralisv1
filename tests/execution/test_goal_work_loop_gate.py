import hashlib
import json

import pytest

from fyralis.foundation import PursuitDispatchDenied
from scripts.qualify_goal_work_loop import (
    NODES,
    PROOF_VERSION,
    ROOT,
    require_goal_loop_proof,
    runtime_versions,
)


@pytest.mark.parametrize("failure", [False, True])
def test_parallel_core_gate_runs_every_collected_node_and_finishes_cleanup(
    tmp_path, monkeypatch, failure
):
    from types import SimpleNamespace

    from scripts.qualify_goal_work_loop import run_checks

    selected = tuple(f"tests/synthetic.py::case_{n}" for n in range(9))
    dispatched = []

    def invoke(command, **kwargs):
        if "--collect-only" in command:
            return SimpleNamespace(returncode=0, stdout="\n".join(selected), stderr="")
        nodes = tuple(value for value in command if value in selected)
        dispatched.extend(nodes)
        path = next(value.split("=", 1)[1] for value in command if value.startswith("--junitxml="))
        from pathlib import Path

        Path(path).write_text(
            '<testsuites><testsuite skipped="0">'
            + "".join('<testcase name="' + value + '"/>' for value in nodes)
            + "</testsuite></testsuites>"
        )
        kwargs["stdout"].write("Native shard finished fixture cleanup\n")
        return SimpleNamespace(returncode=int(failure and selected[0] in nodes))

    monkeypatch.setattr("scripts.qualify_goal_work_loop.subprocess.run", invoke)
    monkeypatch.setattr("scripts.qualify_goal_work_loop.FAST_NODE_IDS", (selected[-1],))
    code, collected = run_checks(tmp_path)
    assert code == int(failure) and collected == selected
    assert sorted(dispatched) == sorted(selected)
    assert (tmp_path / "pytest.log").read_text().count("finished fixture cleanup") == 5
    assert len(json.loads((tmp_path / "shards.json").read_text())) == 5


@pytest.mark.parametrize("failure", [False, True])
def test_critical_gate_uses_four_workers_and_blocks_broad_after_failure(
    tmp_path, monkeypatch, failure
):
    from pathlib import Path
    from threading import Barrier
    from types import SimpleNamespace

    from scripts.qualify_goal_work_loop import run_checks

    selected = tuple(f"tests/synthetic.py::case_{n}" for n in range(8))
    dispatched = []
    together = Barrier(4, timeout=5)

    def invoke(command, **kwargs):
        if "--collect-only" in command:
            return SimpleNamespace(returncode=0, stdout="\n".join(selected), stderr="")
        nodes = tuple(value for value in command if value in selected)
        together.wait()  # A serial critical phase cannot satisfy this native runner contract.
        dispatched.extend(nodes)
        path = next(v.split("=", 1)[1] for v in command if v.startswith("--junitxml="))
        Path(path).write_text(
            '<testsuites><testsuite skipped="0">'
            + "".join('<testcase name="' + value + '"/>' for value in nodes)
            + "</testsuite></testsuites>"
        )
        kwargs["stdout"].write("Finished fixture cleanup\n")
        return SimpleNamespace(returncode=int(failure and selected[0] in nodes))

    monkeypatch.setattr("scripts.qualify_goal_work_loop.subprocess.run", invoke)
    monkeypatch.setattr("scripts.qualify_goal_work_loop.FAST_NODE_IDS", selected[:4])
    code, collected = run_checks(tmp_path)
    assert code == int(failure) and collected == selected
    assert sorted(dispatched) == sorted(selected[:4] if failure else selected)
    assert (tmp_path / "pytest.log").read_text().count("Finished fixture cleanup") == (
        4 if failure else 8
    )


@pytest.mark.parametrize("unknown", [False, True])
def test_normal_responses_share_native_and_host_allowance(tmp_path, unknown):
    from types import SimpleNamespace

    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from scripts.serve_company_preview import AskCalls

    calls = AskCalls(tmp_path / "host", calls=1)
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)
    reserved, settled, sent = [], [], []
    scope = PursuitDispatch(
        "responses",
        lambda *args: reserved.append(args),
        lambda key, **kwargs: settled.append((key, kwargs)),
        lambda: SimpleNamespace(),
        False,
        lambda: None,
    )
    body = {
        "text": {"format": {"schema": {}}},
        "input": "synthetic",
        "reasoning": {"effort": "medium"},
    }

    def send(value):
        sent.append(value)
        if unknown:
            raise ConnectionError("Lost response")
        return {"usage": {"input_tokens": 3, "output_tokens": 4}}

    try:
        with pursuit_dispatch(scope):
            if unknown:
                with pytest.raises(ConnectionError):
                    calls.invoke_response(body, send)
            else:
                assert calls.invoke_response(body, send)["usage"]["output_tokens"] == 4
            if unknown:
                with pytest.raises(PermissionError, match="unknown usage"):
                    calls.invoke_response(body, send)
            else:
                with pytest.raises(PursuitDispatchDenied) as denied:
                    calls.invoke_response(body, send)
                assert denied.value.reason == "model_limit"
        assert len(reserved) == len(settled) == len(sent) == 1
        assert settled[0][1]["known"] is (not unknown)
        assert calls.budget.snapshot()["physical_calls"] == 1
        assert (tmp_path / "host/blocked.json").exists() is unknown
    finally:
        calls.close()


@pytest.mark.parametrize("denied", ["proof", "spending"])
def test_normal_qualified_runner_denies_before_credentials_or_process(tmp_path, denied):
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from fyralis.providers.qualified_transport import QualifiedPursuitTransport

    def reject():
        raise PermissionError("Not authorized")

    def unexpected(*args, **kwargs):
        raise AssertionError("Dispatch occurred before admission")

    transport = QualifiedPursuitTransport(
        model="synthetic",
        receipts=tmp_path / "receipts",
        auth_source=tmp_path / "must-not-read-auth",
        require_proof=reject if denied == "proof" else lambda: None,
        authorize_contact=(lambda _: reject()) if denied == "spending" else unexpected,
    )
    scope = PursuitDispatch("synthetic", unexpected, unexpected, unexpected, False, lambda: None)
    with pursuit_dispatch(scope), pytest.raises(PursuitDispatchDenied, match="Not authorized"):
        transport.runner("ask")(("codex", "--final"), "synthetic", tmp_path, 1)
    assert not (tmp_path / "receipts").exists()


@pytest.mark.parametrize("fault", [None, "missing", "failed", "stale", "foreign", "tampered"])
def test_native_gate_rejects_before_provider_construction(tmp_path, monkeypatch, fault):
    monkeypatch.setattr(
        "scripts.qualify_goal_work_loop.source_manifest", lambda: {"current": "hash"}
    )
    (tmp_path / "pytest.log").write_text("synthetic passing log")
    (tmp_path / "junit.xml").write_text("synthetic passing results")
    proof = {
        "version": PROOF_VERSION,
        "checkout": str(ROOT.resolve()),
        "manifest": {"current": "hash"},
        "nodes": list(NODES),
        "runtime": runtime_versions(),
        "passed": True,
        "physical_model_contacts": 0,
        "company_account_contacts": 0,
        "log_sha256": hashlib.sha256((tmp_path / "pytest.log").read_bytes()).hexdigest(),
        "junit_sha256": hashlib.sha256((tmp_path / "junit.xml").read_bytes()).hexdigest(),
    }
    if fault == "failed":
        proof["passed"] = False
    if fault == "stale":
        proof["manifest"] = {"old": "hash"}
    if fault == "foreign":
        proof["checkout"] = "/foreign-checkout"
    path = tmp_path / "proof.json"
    if fault != "missing":
        path.write_text(json.dumps(proof))
    if fault == "tampered":
        (tmp_path / "pytest.log").write_text("changed log")
    contacts = []

    def construct_provider():
        require_goal_loop_proof(path)
        contacts.append("constructed")

    if fault is None:
        construct_provider()
        assert contacts == ["constructed"]
    else:
        with pytest.raises(PermissionError):
            construct_provider()
        assert contacts == []


def test_normal_cli_counts_each_http_in_both_host_and_pursuit_pool(tmp_path, monkeypatch):
    import http.client
    import re
    import subprocess
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    from fyralis.execution.goal_pursuit import PursuitAllowance
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from scripts.serve_company_preview import AskCalls

    calls = AskCalls(tmp_path / "host", calls=2)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None, auth_source=auth)
    allowance = PursuitAllowance(
        model_limit=4, tool_limit=4, deadline=datetime.now(UTC) + timedelta(minutes=1)
    )
    outstanding = set()

    def reserve(key, kind):
        nonlocal allowance
        outstanding.add(key)
        allowance = allowance.model_copy(update={"model_calls": allowance.model_calls + 1})

    def settle(key, known, receipt=None):
        assert known
        outstanding.remove(key)

    upstream_calls = []

    class Upstream:
        def __init__(self, *args, **kwargs):
            self.sent = False

        def request(self, *args, **kwargs):
            upstream_calls.append(args)

        def getresponse(self):
            return SimpleNamespace(status=200, getheaders=lambda: [], read1=self.read)

        def read(self, size):
            if self.sent:
                return b""
            self.sent = True
            return b'{"usage":{"input_tokens":3,"output_tokens":4}}'

        def close(self):
            pass

    statuses = []

    def process(command, prompt, workspace, timeout, **kwargs):
        option = next(v for v in command if '.base_url="http://' in v)
        url = option.split('="', 1)[1].rstrip('"')
        port = int(re.search(r"127\.0\.0\.1:(\d+)", url)[1])
        path = url.split(str(port), 1)[1] + "/responses"
        for _ in range(3):
            client = http.client.HTTPConnection("127.0.0.1", port)
            client.request(
                "POST",
                path,
                json.dumps({"model": "synthetic"}),
                {"Content-Type": "application/json"},
            )
            response = client.getresponse()
            statuses.append(response.status)
            response.read()
            client.close()
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(http.client, "HTTPSConnection", Upstream)
    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", process)
    scope = PursuitDispatch("normal", reserve, settle, lambda: allowance, False, lambda: None)
    try:
        with pursuit_dispatch(scope), pytest.raises(PursuitDispatchDenied) as denied:
            calls.invoke(("codex", "final"), "synthetic", tmp_path, 10)
        assert denied.value.reason == "model_limit"
        assert statuses == [200, 200, 403]
        assert (
            len(upstream_calls)
            == calls.budget.snapshot()["physical_calls"]
            == allowance.model_calls
            == 2
        )
        assert not outstanding and auth.read_text() == "{}"
        assert not list((tmp_path / "host").rglob("private-model-home"))
    finally:
        calls.close()


def test_core_screen_failure_stops_before_broad_regressions(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    import scripts.qualify_goal_work_loop as gate

    selected = ("tests/synthetic.py::critical", "tests/synthetic.py::regression")
    sent = []

    def invoke(command, **kwargs):
        if "--collect-only" in command:
            return SimpleNamespace(returncode=0, stdout="\n".join(selected), stderr="")
        nodes = tuple(n for n in command if n in selected)
        sent.extend(nodes)
        target = next(a.split("=", 1)[1] for a in command if a.startswith("--junitxml="))
        Path(target).write_text(
            '<testsuites><testsuite skipped="0">'
            '<testcase name="critical"><failure/></testcase></testsuite></testsuites>'
        )
        kwargs["stdout"].write("Critical consumer failed; fixture cleanup finished\n")
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(gate, "FAST_NODE_IDS", (selected[0],), raising=False)
    monkeypatch.setattr(gate.subprocess, "run", invoke)
    code, collected = gate.run_checks(tmp_path)
    assert code == 1 and collected == selected
    assert sent == [selected[0]]


def test_missing_critical_target_blocks_before_any_test_dispatch(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import scripts.qualify_goal_work_loop as gate

    def collect_only(command, **kwargs):
        assert "--collect-only" in command
        return SimpleNamespace(returncode=0, stdout="tests/synthetic.py::present\n", stderr="")

    monkeypatch.setattr(gate, "FAST_NODE_IDS", ("tests/synthetic.py::missing",))
    monkeypatch.setattr(gate.subprocess, "run", collect_only)
    assert gate.run_checks(tmp_path)[0] == 1


def test_execution_inventory_failure_stops_before_native_shards(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    from scripts import qualify_goal_work_loop as gate

    selected = (gate.EXECUTION_MATRIX, "tests/synthetic.py::critical", "tests/synthetic.py::broad")
    dispatched = []

    def invoke(command, **kwargs):
        if "--collect-only" in command:
            return SimpleNamespace(returncode=0, stdout="\n".join(selected), stderr="")
        dispatched.extend(node for node in command if node in selected)
        report = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--junitxml="))
        Path(report).write_text(
            '<testsuite><testcase name="inventory"><failure/></testcase></testsuite>'
        )
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(gate, "FAST_NODE_IDS", selected[:2])
    monkeypatch.setattr(gate.subprocess, "run", invoke)
    assert gate.run_checks(tmp_path) == (1, selected)
    assert dispatched == [gate.EXECUTION_MATRIX]
    assert (tmp_path / "junit.xml").read_text().count("<failure") == 1
