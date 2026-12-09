import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.product import ProductGoalBrowserHttpApp
from tests.product.test_browser_product_e2e import invoke
from tests.support.goal_work_app_proof import (
    SECRET,
    create_environment,
    prepare_inputs_and_goal,
    verification,
)


def test_native_goal_launch_local_verification_and_replay_without_learning(
    connection_factory, tmp_path, tenant
):
    env = create_environment(connection_factory, tmp_path, tenant)
    prepare_inputs_and_goal(env)
    baseline = env.protected()
    launch = dict(
        command_id="native-goal-work",
        proposal_digest=env.next.proposal_digest,
        values={"workspace": "company-files"},
        execution=env.runtime.capability_execution,
    )
    frame = env.runtime.goal_next.launch_prepared_work(
        env.principal, env.goal.goal_id, env.next.run_id, **launch
    )
    assert frame.status == "queued"
    env.source_grant(True)
    with pytest.raises(PermissionError):
        env.runtime.work.tick(env.principal, frame.request.command_id)
    assert not env.work_model.calls
    env.source_grant(False)
    for _ in range(10):
        frame = env.runtime.work.tick(env.principal, frame.request.command_id)
        if frame.status == "completed":
            break
        assert frame.status == "running", frame.model_dump_json()
    assert frame.status == "completed", frame.model_dump_json()
    assert verification(frame)[-1]["valid"] is True
    assert frame.request.goal_id == env.goal.goal_id
    assert frame.request.goal_next_run_id == env.next.run_id
    replay = env.runtime.goal_next.launch_prepared_work(
        env.principal, env.goal.goal_id, env.next.run_id, **launch
    )
    assert replay == frame
    # The original command's expected mistake can be corrected through the actual session
    # boundary without another work/model/effect admission.
    origin = "http://127.0.0.1:5198"
    browser = ProductGoalBrowserHttpApp(
        env.runtime,
        policy=env.policy,
        bearer_secret=SecretStr(SECRET),
        origin=origin,
        secure_cookie=False,
    )
    path = f"/goals/{env.goal.goal_id}/next/{env.next.run_id}/work"
    command = {
        "command_id": frame.request.command_id,
        "proposal_digest": env.next.proposal_digest,
        "values": {"workspace": "company-files"},
    }
    assert invoke(browser, method="GET", path="/work/" + frame.request.command_id)[0] == 401
    status, headers, raw = invoke(
        browser,
        method="POST",
        path="/session",
        headers=((b"origin", origin.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    safe = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", origin.encode()),
    )
    assert invoke(browser, method="POST", path=path, headers=safe, body=command)[0] == 403
    safe += ((b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),)
    status, _, raw = invoke(browser, method="POST", path=path, headers=safe, body=command)
    assert status == 202 and json.loads(raw)["work"] == frame.model_dump(mode="json")
    assert env.protected() == baseline
    assert len(env.work_model.calls) == frame.model_calls
    env.source_grant(True)
    with pytest.raises(PermissionError):
        env.runtime.work.read(env.principal, frame.request.command_id)
    env.source_grant(False)
    assert env.runtime.work.read(env.principal, frame.request.command_id) == frame


def test_browser_host_for_explicit_goal_work_qualification(connection_factory, tmp_path, tenant):
    destination = os.environ.get("FYRALIS_GOAL_WORK_BROWSER_PROOF")
    if not destination:
        pytest.skip("Explicit bounded browser qualification only")
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    env = create_environment(connection_factory, root / "fixture", tenant)
    prepare_inputs_and_goal(env)
    baseline = env.protected()
    with socket.socket() as chosen:
        chosen.bind(("127.0.0.1", 0))
        port = chosen.getsockname()[1]
    with connection_factory() as c:
        database, oid = c.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    metadata = {
        "database": database,
        "database_oid": oid,
        "tenant": str(tenant),
        "port": port,
        "origin": f"http://127.0.0.1:{port}",
        "workspace": str(env.root),
        "now": env.now.isoformat(),
        "static_root": str(Path("plugins/web/client/dist").resolve()),
        "protected": baseline,
        "goal_id": env.goal.goal_id,
        "next_run_id": env.next.run_id,
        "seed": {
            "company": env.seeded.company.model_dump(mode="json"),
            "actor": env.seeded.actor.model_dump(mode="json"),
            "records": [r.model_dump(mode="json") for r in env.seeded.records],
            "bindings": [r.model_dump(mode="json") for r in env.seeded.bindings],
            "demonstrations": list(env.seeded.demonstrations),
            "sources": list(env.seeded.sources),
        },
    }
    metadata_path = root / "fixture.json"
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
    feedback = [
        r.repair_scope.model_dump(mode="json") for r in env.goal_model.calls if r.repair_scope
    ]
    (root / "fixture-correction.json").write_text(json.dumps(feedback, indent=2) + "\n")
    children, streams = [], []

    def start():
        (root / "ready.json").unlink(missing_ok=True)
        stream = (root / f"host-{len(children) + 1}.log").open("w")
        streams.append(stream)
        child = subprocess.Popen(
            [sys.executable, "-m", "tests.support.goal_work_browser_host", str(metadata_path)],
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
        children.append(child)
        deadline = time.monotonic() + 12
        while not (root / "ready.json").exists():
            assert child.poll() is None, f"Host exited; inspect {stream.name}"
            assert time.monotonic() < deadline, "Native fixture host startup timed out"
            time.sleep(0.05)
        return child

    def stop(child):
        if child.poll() is None:
            child.terminate()
        assert child.wait(timeout=20) == 0

    current = start()
    print("BROWSER_PROOF_READY " + metadata["origin"], flush=True)
    deadline = time.monotonic() + 45 * 60
    last = None
    finished = False
    try:
        while time.monotonic() < deadline:
            assert current.poll() is None, "Fixture host exited during browser proof"
            control_path = root / "parent-command.json"
            if control_path.exists():
                command = json.loads(control_path.read_text())
                if command["id"] != last:
                    last = command["id"]
                    if command["operation"] == "restart":
                        stop(current)
                        current = start()
                    elif command["operation"] == "finish":
                        stop(current)
                        finished = True
                    else:
                        raise ValueError("Unknown parent fixture command")
                    (root / "parent-result.json").write_text(
                        json.dumps({"id": last, "pid": current.pid, "finished": finished}) + "\n"
                    )
                    if finished:
                        break
            time.sleep(0.1)
        assert finished, "Bounded browser fixture must be explicitly completed"
        assert len(children) >= 2, "Exercise an actual process restart"
        assert env.protected() == baseline
        with connection_factory() as c:
            rows = c.execute("SELECT frame_json FROM tool_execution.work").fetchall()
        assert len(rows) == 1
        frame = json.loads(rows[0][0])
        assert frame["status"] == "completed"
        assert frame["model_calls"] == 6 and frame["tool_calls"] == 4
        assert frame["request"]["goal_id"] == env.goal.goal_id
        assert (root / "browser-downloaded.xlsx").is_file(), (
            "Download the actual verified artifact in the browser"
        )
        (root / "final-frame.json").write_text(json.dumps(frame, indent=2) + "\n")
        (root / "proof.json").write_text(
            json.dumps(
                {
                    "protected_unchanged": True,
                    "children": [c.pid for c in children],
                    "completed": True,
                    "work_count": 1,
                    "model_calls": 6,
                    "tool_calls": 4,
                    "live_provider_calls": 0,
                    "learning_calls_during_journey": 0,
                    "fixture_goal_choices": len(env.goal_model.calls),
                    "source_setup": (
                        "Synthetic pre-published fixture; "
                        "not a Learning or model-quality qualification"
                    ),
                },
                indent=2,
            )
            + "\n"
        )
    finally:
        for child in children:
            if child.poll() is None:
                stop(child)
        for stream in streams:
            stream.close()
