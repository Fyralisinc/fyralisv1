"""Preflight, native saved-model execution, fresh replay and retirement as one gate."""

import builtins
import json
from pathlib import Path

import pytest

from scripts.qualify_learning_saved_flow import ReplayCursor, preflight, retire, run


def write(path, value):
    path.write_text(json.dumps(value))


@pytest.mark.parametrize("case", ["normal", "nested"])
@pytest.mark.postgres
def test_frozen_harness_reconstructs_saved_model_flow_replays_then_retires(
    tmp_path, case, record_property
):
    root = tmp_path / case
    run(root, case)
    assert json.loads((root / "result.json").read_text())["passed"]
    operation = json.loads((root / "complete-operation.json").read_text())
    assert operation["scope"] == "synthetic_saved_model_native_pass"
    assert operation["status"] == "completed"
    assert operation["total_host_seconds"] > 0
    assert operation["cold_replay_seconds"] > 0
    assert operation["work"]["sql_statements"] > 0
    assert operation["work"]["transaction_commits"] > 0
    assert operation["canonical_readback"]["status"] == "completed"
    names = {span["name"] for span in operation["spans"]}
    assert {
        "native_pass",
        "durable_pass_readback",
        "capability_publication",
        "effect_acknowledgement",
        "effect_publication",
        "seed_completion",
        "pass_finalization",
    } <= names
    tools = [span for span in operation["spans"] if span["kind"] == "tool_post"]
    assert any(span["tool"] == "publish_learning_capabilities" for span in tools)
    assert any(span["tool"] == "submit_learning_result" for span in tools)
    assert all(span["wire_response_complete"] for span in tools)
    assert operation["timing"]["mcp_post_union_seconds"] <= operation["total_host_seconds"]
    assert (
        abs(
            operation["timing"]["mcp_post_union_seconds"]
            + operation["timing"]["outside_mcp_post_seconds"]
            - operation["total_host_seconds"]
        )
        < 1e-6
    )
    functional = json.loads((root / "result.json").read_text())
    assert functional["qualification_kind"] == "functional_saved_model_replay"
    assert functional["performance_qualified"] is False
    assert json.loads((root / "result.json").read_text())["model_calls"] == 0
    assert json.loads((root / "preflight.json").read_text())["passed"]
    cold = json.loads((root / "cold-replay.json").read_text())
    assert cold["passed"] and cold["providers"] == 0 and cold["sql"].get("write_attempts", 0) == 0
    assert cold["unchanged_scopes"] >= 140
    assert json.loads((root / "retired.json").read_text())["absent"]
    custody = json.loads((root / "custody.json").read_text())
    assert custody["semantic_runs.capability_versions"]
    assert custody["evidence.items"] and custody["objects.objects"]
    assert custody["semantic_runs.learning_passes"]
    before = {p.name: p.read_bytes() for p in root.glob("*.json")}
    # A repeated output path fails before work and never overwrites the earlier receipt.
    with pytest.raises(FileExistsError):
        run(root, case)
    assert {p.name: p.read_bytes() for p in root.glob("*.json")} == before
    record_property("qualification_directory", str(root))
    record_property(
        "proof", json.dumps({"case": case, "cold": cold["sql"], "retired": True, "models": 0})
    )


def test_preflight_detects_output_collision_before_database_or_dispatch(tmp_path, monkeypatch):
    write(tmp_path / "runtime-manifest.json", {"files": {}})
    write(tmp_path / "result.json", {"old": "preserve"})
    monkeypatch.setattr("psycopg.connect", lambda *a, **k: pytest.fail("No DB before preflight"))
    with pytest.raises(FileExistsError, match="output already exists"):
        preflight(tmp_path)
    assert json.loads((tmp_path / "result.json").read_text()) == {"old": "preserve"}
    assert not (tmp_path / "preflight.json").exists()


def test_preflight_import_failure_precedes_database_and_retains_failure(tmp_path, monkeypatch):
    write(tmp_path / "runtime-manifest.json", {"files": {}})
    original = builtins.__import__

    def missing(name, *args, **kwargs):
        if name == "tests.support.semantic_loop_scientific_learning":
            raise ModuleNotFoundError("Controlled missing fixture dependency")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", missing)
    monkeypatch.setattr("psycopg.connect", lambda *a, **k: pytest.fail("No DB before imports"))
    with pytest.raises(ModuleNotFoundError, match="Controlled missing"):
        preflight(tmp_path)
    assert not (tmp_path / "database.json").exists()
    assert not (tmp_path / "preflight.json").exists()


def test_retirement_requires_successful_cold_proof_before_any_database_action(
    tmp_path, monkeypatch
):
    write(tmp_path / "runtime-manifest.json", {"files": {}})
    write(tmp_path / "canonical.json", {"passed": True})
    write(tmp_path / "cold-replay.json", {"passed": False})
    monkeypatch.setattr(
        "psycopg.connect", lambda *a, **k: pytest.fail("Never retire unproven work")
    )
    with pytest.raises(RuntimeError, match="before retirement"):
        retire(tmp_path)
    assert not (tmp_path / "retired.json").exists()


def test_replay_guard_allows_identity_merge_alias_and_locks_but_blocks_writes(connection_factory):
    with connection_factory() as c, ReplayCursor(c) as cursor:
        assert cursor.execute("SELECT 1 AS merge").fetchone() == (1,)
        assert cursor.execute("SELECT 1 FOR UPDATE").fetchone() == (1,)
        for query in (
            "UPDATE objects.objects SET canonical_name=canonical_name",
            "WITH changed AS (DELETE FROM objects.objects RETURNING *) SELECT * FROM changed",
            "SELECT nextval('anything')",
            "COPY objects.objects TO STDOUT",
        ):
            with pytest.raises(AssertionError, match="write"):
                cursor.execute(query)


def test_acknowledged_recovery_cannot_hide_a_failed_harness_driver(
    tmp_path, monkeypatch, connection_factory
):
    from scripts import qualify_learning_saved_flow as harness

    write(tmp_path / "runtime-manifest.json", {"files": {}})
    monkeypatch.setattr(harness, "connect_owned", lambda *a, **k: connection_factory())
    original = Path.write_text

    def fail_after_ack(path, *args, **kwargs):
        if path.name == "learning-pass-response.json":
            raise OSError("Controlled harness response-write failure after publication")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_after_ack)
    with pytest.raises(AssertionError, match="Harness driver failed"):
        harness.execute(tmp_path, "normal")
    assert not (tmp_path / "canonical.json").exists()
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)


@pytest.mark.postgres
def test_failed_cold_proof_retains_data_then_explicit_replay_recovers_without_dispatch(
    tmp_path, monkeypatch
):
    import os
    import subprocess

    from scripts import qualify_learning_saved_flow as harness

    root = tmp_path / "cold-failure"
    transport = subprocess.run

    def failed_cold(command, *args, **kwargs):
        if "cold" in command:
            raise subprocess.CalledProcessError(91, command)
        return transport(command, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(subprocess, "run", failed_cold)
        with pytest.raises(subprocess.CalledProcessError):
            harness.run(root, "normal")
    assert json.loads((root / "failure.json").read_text())["database_retained_for_missing_proof"]
    assert not (root / "retired.json").exists()
    assert json.loads((root / "canonical.json").read_text())["passed"]
    custody = (root / "custody.json").read_bytes()
    with harness.connect_owned(root) as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (1,)
    # Replay is an explicit provider-free recovery, not a repeat of saved-model execution.
    environment = {
        **os.environ,
        "PYTHONPATH": str(root / "runtime/src") + ":" + str(root / "runtime"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    transport(harness.frozen_command(root, "cold"), env=environment, check=True, timeout=60)
    cold = json.loads((root / "cold-replay.json").read_text())
    assert cold["passed"] and cold["providers"] == 0
    assert cold["sql"].get("write_attempts", 0) == 0
    assert (root / "custody.json").read_bytes() == custody
    harness.retire(root)
    assert json.loads((root / "retired.json").read_text())["absent"]
    assert not (root / "result.json").exists(), (
        "Do not rewrite the original failed attempt as success"
    )
