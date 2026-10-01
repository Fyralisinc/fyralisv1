"""Recovery tooling must fail before cloning/spending, preserve receipts, and replay cheaply."""

import copy
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from psycopg import sql

from fyralis.foundation import TenantId
from scripts import alpen_recovery as recovery
from scripts.alpen_worker import digest, read, write
from tests.support.app_shared_identity_batch import staged
from tests.support.providers_shared_identity_core import final


def suite(tmp_path):
    previous = {"identity_batch": None, **final()}
    sibling = copy.deepcopy(previous["response"]["objects"][0])
    sibling["object"] = "sibling"
    previous["response"]["objects"].append(sibling)
    feedback = {
        "code": "canonical_admission_rejected",
        "errors": ["object_state_visible_target_support_only"],
        "semantic_rows": {
            "object_sections": [{"index": 0}],
            "goal_rows": [],
            "opening_rows": [],
            "decision_rows": [],
        },
    }
    replacement = copy.deepcopy(previous["response"]["objects"][0])
    replacement["beliefs"] = []
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
        "object_edits": [{"index": 0, "replacement": replacement}],
        "opening_edits": [],
        "decision_edits": [],
    }
    expected = copy.deepcopy(previous)
    expected["response"]["objects"] = [sibling]
    case = {"name": "support-only-section-deletion", "readable_evidence": ["h_trigger"]}
    for key, value in dict(
        previous=previous, repair=repair, feedback=feedback, expected=expected
    ).items():
        p = tmp_path / f"{key}.json"
        write(p, value)
        case[key] = {"path": p.name, "sha256": digest(p)}
    spec = tmp_path / "suite.json"
    write(spec, {"cases": [case]})
    return spec


def test_receipt_suite_replays_removal_preserves_siblings_and_rejects_changed_receipt(tmp_path):
    spec = suite(tmp_path)
    result = recovery.replay_suite(spec)
    assert result["live_provider_calls"] == 0 and result["cases"][0]["passed"]
    (tmp_path / "repair.json").write_text("{}")
    with pytest.raises(ValueError, match="receipt_changed"):
        recovery.replay_suite(spec)


@pytest.mark.parametrize(
    "statuses", [("pending", "published"), ("published", "pending"), ("processing", "pending")]
)
def test_mixed_batch_publication_blocks_recovery(tmp_path, statuses):
    write(tmp_path / "manifest.json", {"batches": [{"ordinal": 1, "route_event_ids": ["a", "b"]}]})
    with pytest.raises(RuntimeError, match="inexact"):
        recovery.pending_batches(tmp_path, dict(zip(("a", "b"), statuses, strict=True)))


def test_alive_worker_blocks_even_if_receipts_are_stale(tmp_path, monkeypatch):
    bundle = tmp_path / "old"
    bundle.mkdir()
    (bundle / "worker.pid").write_text(str(os.getppid()))
    monkeypatch.setattr(
        recovery.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(stdout=f"S python {bundle}/qualification.py run"),
    )
    with pytest.raises(RuntimeError, match="still_alive"):
        recovery.assert_stopped(tmp_path)


def test_exclusive_worker_lock_blocks_second_owner(tmp_path):
    with recovery.exclusive(tmp_path), pytest.raises(BlockingIOError), recovery.exclusive(tmp_path):
        pytest.fail("two owners acquired the lock")


def test_supervisor_reports_unexpected_exit_immediately(tmp_path, monkeypatch):
    write(tmp_path / "progress.json", {"status": "running", "batch_ordinal": 1})
    monkeypatch.setattr(recovery, "assert_stopped", lambda _: None)
    monkeypatch.setattr(
        recovery.subprocess,
        "Popen",
        lambda *a, **k: SimpleNamespace(wait=lambda: -9, send_signal=lambda _: None),
    )
    notifications = []
    monkeypatch.setattr(recovery, "notify_exit", lambda *args: notifications.append(args))
    recovery.supervise(tmp_path)
    assert read(tmp_path / "unexpected-exit.json")["exit_code"] == -9
    assert len(notifications) == 1


@pytest.mark.parametrize("fault", [None, "disk", "proof", "saved_response", "unready"])
def test_prepare_disposable_clone_or_fail_before_clone(
    tmp_path, connection_factory, monkeypatch, fault
):
    parent, destination, repo = (tmp_path / n for n in ("parent", "destination", "repo"))
    parent.mkdir()
    for directory in ("src", "migrations", "scripts"):
        (repo / directory).mkdir(parents=True)
    (repo / "pyproject.toml").write_text('[project]\nname="test"\n')
    if fault is None:
        actual = Path(__file__).resolve().parents[2]
        for directory in ("src", "migrations"):
            shutil.copytree(
                actual / directory,
                repo / directory,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
    # Real committed fixture checkout; no user repository changes.
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.test",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=repo,
        check=True,
    )
    _app, ids, _viewer = staged(
        connection_factory, TenantId("tenant-alpen"), ("Start Project Lantern.",)
    )
    with connection_factory() as connection:
        database = connection.info.dbname
        if fault != "unready":
            connection.execute("UPDATE evidence.route_outbox SET identity_ready=true")
        routes = [r[0] for r in connection.execute("SELECT event_id FROM evidence.route_outbox")]
    batch = {"ordinal": 153, "evidence_ids": [str(i) for i in ids], "route_event_ids": routes}
    write(parent / "manifest.json", {"database": database, "configuration": {}, "batches": [batch]})
    folder = parent / "batch-0153"
    folder.mkdir()
    write(
        folder / "failure.json", {"type": "ValueError", "physical_calls": 0, "message": "synthetic"}
    )
    if fault == "saved_response":
        (folder / "call-1-response.json").write_text("{}")
    proof = tmp_path / "gate.json"
    write(
        proof,
        {"passed": True, "runtime_file_hashes": recovery.hashes(repo) if fault != "proof" else {}},
    )
    if fault == "disk":
        monkeypatch.setattr(recovery.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    name = "fyralis_recovery_test_" + uuid.uuid4().hex
    try:
        if fault:
            with pytest.raises(
                RuntimeError,
                match={
                    "disk": "disk_space",
                    "proof": "proof_does_not_match",
                    "saved_response": "select_replay",
                    "unready": "not_ready",
                }[fault],
            ):
                recovery.prepare(parent, destination, name, repo, proof)
            with psycopg.connect(dbname="postgres") as admin:
                assert (
                    admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                    is None
                )
            assert not destination.exists()
        else:
            result = recovery.prepare(parent, destination, name, repo, proof)
            assert result["status"] == "prepared_not_started"
            assert recovery.route_status(name, [batch]) == recovery.route_status(database, [batch])
            assert read(destination / "manifest.json")["batches"] == [batch]
            assert not (destination / "worker.pid").exists()
    finally:
        # Delete only this test's UUID database; production artifacts never enter these tests.
        with psycopg.connect(dbname="postgres", autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


def test_verify_bundle_rejects_changed_worker(tmp_path):
    root = tmp_path / "runtime"
    root.mkdir()
    script = root / "worker.py"
    script.write_text("original")
    expected = {"worker.py": digest(script)}
    write(tmp_path / "manifest.json", {"runtime_file_hashes": expected})
    write(tmp_path / "gate-acceptance.json", {"passed": True, "runtime_file_hashes": expected})
    assert recovery.verify_bundle(tmp_path)
    script.write_text("changed")
    with pytest.raises(RuntimeError, match="runtime_changed"):
        recovery.verify_bundle(tmp_path)


def test_reused_historical_pid_does_not_block_recovery(tmp_path, monkeypatch):
    bundle = tmp_path / "old"
    bundle.mkdir()
    (bundle / "worker.pid").write_text(str(os.getppid()))
    monkeypatch.setattr(
        recovery.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="S unrelated-process")
    )
    monkeypatch.setattr(recovery.subprocess, "check_output", lambda *a, **k: "")
    recovery.assert_stopped(tmp_path)


def test_runtime_verification_checks_frozen_membership_and_isolated_database(tmp_path):
    parent, bundle = tmp_path / "parent", tmp_path / "child"
    parent.mkdir()
    bundle.mkdir()
    batch = {"ordinal": 1, "route_event_ids": ["a"], "evidence_ids": ["e"]}
    write(parent / "manifest.json", {"database": "original", "batches": [batch]})
    manifest = {
        "parent_bundle": str(parent),
        "parent_manifest_sha256": digest(parent / "manifest.json"),
        "source_database": "original",
        "database": "clone",
        "batches": [batch],
        "runtime_file_hashes": {},
    }
    write(bundle / "gate-acceptance.json", {"passed": True, "runtime_file_hashes": {}})
    write(bundle / "manifest.json", manifest)
    assert recovery.verify_bundle(bundle)
    write(bundle / "manifest.json", {**manifest, "database": "original"})
    with pytest.raises(RuntimeError, match="isolated"):
        recovery.verify_bundle(bundle)
    write(
        bundle / "manifest.json", {**manifest, "batches": [{**batch, "evidence_ids": ["changed"]}]}
    )
    with pytest.raises(RuntimeError, match="membership_changed"):
        recovery.verify_bundle(bundle)


def test_process_detection_matches_arguments_not_shell_source(tmp_path):
    legacy = f"python3 {tmp_path}/bundle/qualification.py run"
    current = f"python3 -m scripts.alpen_worker {tmp_path}/bundle"
    supervisor = f"python3 -m scripts.alpen_recovery supervise {tmp_path}/bundle"
    assert all(
        recovery.is_worker_command(command, tmp_path) for command in (legacy, current, supervisor)
    )
    assert not recovery.is_worker_command(f"zsh -lc '{legacy}'", tmp_path)
    assert not recovery.is_worker_command(
        f"python3 -c 'from scripts.alpen_worker import read; print({str(tmp_path)!r})'", tmp_path
    )
    assert not recovery.is_worker_command(current, tmp_path / "other")


@pytest.mark.parametrize(
    "missing", [None, "src/fyralis/evidence/signal_types.md", "migrations/manifest.json"]
)
def test_frozen_runtime_loads_real_package_resources_before_spend(tmp_path, missing):
    repo = Path(__file__).resolve().parents[2]
    inventory = recovery.hashes(repo)
    assert "src/fyralis/evidence/signal_types.md" in inventory
    assert "migrations/manifest.json" in inventory
    assert "src/fyralis/py.typed" in inventory
    if missing:
        # Reproduce an incomplete freezer inventory, not a developer-tree import.
        del inventory[missing]
        with pytest.raises(subprocess.CalledProcessError):
            recovery.freeze_runtime(repo, tmp_path / "runtime", inventory)
    else:
        recovery.freeze_runtime(repo, tmp_path / "runtime", inventory)
        assert recovery.hashes(tmp_path / "runtime") == inventory
