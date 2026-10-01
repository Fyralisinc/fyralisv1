"""Provider-free recovery planning, qualification and explicit isolated preparation.

No command implicitly resumes a run. `prepare` clones; `launch` spends live calls.
"""

import argparse
import contextlib
import fcntl
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

from scripts.alpen_worker import (
    TENANT,
    append,
    digest,
    failure_summary,
    notify_exit,
    read,
    request_digest,
    verify_bundle,
    write,
)


def hashes(repo):
    files = [
        p
        for base in ("src", "migrations", "scripts")
        for p in (repo / base).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    ]
    files.append(repo / "pyproject.toml")
    if (repo / "uv.lock").exists():
        files.append(repo / "uv.lock")
    return {str(p.relative_to(repo)): digest(p) for p in sorted(files)}


def freeze_runtime(repo, destination, expected):
    for name in expected:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / name, target)
    if hashes(destination) != expected:
        raise RuntimeError("runtime_changed_during_freeze")
    # Exercise package data from the copied tree, before cloning or paying for inference.
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; import fyralis; "
            "assert Path(fyralis.__file__).resolve().is_relative_to(Path.cwd() / 'src'); "
            "from fyralis.evidence.signal_types import signal_type_catalog; "
            "from fyralis.app.migrations import load_migration_bundle; "
            "signal_type_catalog(); load_migration_bundle()",
        ],
        cwd=destination,
        env={**os.environ, "PYTHONPATH": str(destination / "src") + os.pathsep + str(destination)},
        check=True,
        capture_output=True,
        text=True,
    )


@contextlib.contextmanager
def exclusive(parent):
    with (parent / ".alpen-worker.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def is_worker_command(command, parent):
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    if not args or not Path(args[0]).name.startswith("python"):
        return False
    if len(args) >= 4 and args[1:3] == ["-m", "scripts.alpen_worker"]:
        return Path(args[3]).resolve().parent == parent.resolve()
    if len(args) >= 5 and args[1:4] == ["-m", "scripts.alpen_recovery", "supervise"]:
        return Path(args[4]).resolve().parent == parent.resolve()
    return (
        len(args) >= 3
        and args[2] == "run"
        and Path(args[1]).name == "qualification.py"
        and Path(args[1]).resolve().parent.parent == parent.resolve()
    )


def assert_stopped(parent):
    for pidfile in parent.glob("*/worker.pid"):
        pid = int(pidfile.read_text().strip())
        if pid == os.getpid():
            continue
        process = (
            subprocess.run(
                ["ps", "-p", str(pid), "-o", "stat=,command="],
                text=True,
                capture_output=True,
                check=False,
            )
            .stdout.strip()
            .split(maxsplit=1)
        )
        # Historical PIDs can be reused; match executable/arguments, not shell text.
        if (
            len(process) == 2
            and not process[0].startswith("Z")
            and is_worker_command(process[1], parent)
        ):
            raise RuntimeError(f"worker_pid_still_alive: {pidfile}")
    listing = subprocess.check_output(["ps", "-axo", "pid=,command="], text=True)
    for line in listing.splitlines():
        pid, command = line.strip().split(maxsplit=1)
        if int(pid) != os.getpid() and is_worker_command(command, parent):
            raise RuntimeError("unreceipted_or_orphaned_worker_active")


def route_status(database, batches):
    ids = [event for batch in batches for event in batch["route_event_ids"]]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("empty_or_duplicate_frozen_routes")
    with psycopg.connect(
        dbname=database, options="-c default_transaction_read_only=on"
    ) as connection:
        rows = connection.execute(
            "SELECT e.event_id,e.status,e.identity_ready AND (e.route_readiness_policy IS NULL OR "
            "(e.route_readiness_policy='source_ingestion_v1' AND EXISTS ("
            "SELECT 1 FROM evidence.route_readiness r WHERE r.tenant_id=e.tenant_id "
            "AND r.route_event_id=e.event_id AND r.readiness_policy=e.route_readiness_policy "
            "AND r.current_decision='READY_FOR_THINK'))) "
            "FROM evidence.route_outbox e WHERE e.tenant_id=%s AND e.event_id=ANY(%s)",
            (TENANT, ids),
        ).fetchall()
    if {row[0] for row in rows} != set(ids):
        raise RuntimeError("frozen_route_membership_missing")
    if any(status == "pending" and not ready for _, status, ready in rows):
        raise RuntimeError("frozen_routes_not_ready_for_assimilation")
    return {event: status for event, status, _ in rows}


def pending_batches(parent, statuses):
    remaining = []
    pending_seen = False
    for batch in read(parent / "manifest.json")["batches"]:
        state = {statuses[event] for event in batch["route_event_ids"]}
        if state == {"published"} and not pending_seen:
            receipt = read(parent / f"batch-{batch['ordinal']:04d}" / "execution-summary.json")
            if receipt["status"] != "complete" or not receipt["exact_route_publication"]:
                raise RuntimeError("completed_batch_receipt_mismatch")
        elif state == {"pending"}:
            pending_seen = True
            remaining.append(batch)
        else:
            raise RuntimeError("inexact_or_noncontiguous_publication")
    if not remaining:
        raise RuntimeError("nothing_pending")
    return remaining


def durable_recovery(database, batch):
    with psycopg.connect(
        dbname=database, options="-c default_transaction_read_only=on"
    ) as connection:
        rows = connection.execute(
            "SELECT DISTINCT s.batch_id, "
            "s.recovery_json->'state_draft'->>'atomic_joint_status', "
            "s.recovery_json->'state_draft' ? 'proposal' "
            "FROM workflow_assimilation.shared_identity_sessions s "
            "JOIN workflow_assimilation.batch_members m USING (tenant_id,batch_id) "
            "WHERE m.tenant_id=%s AND m.event_id=ANY(%s)",
            (TENANT, batch["route_event_ids"]),
        ).fetchall()
    if len(rows) > 1:
        raise RuntimeError("frozen_routes_span_multiple_durable_batches")
    return (
        {"batch_id": rows[0][0], "status": rows[0][1], "has_proposal": bool(rows[0][2])}
        if rows
        else {"has_proposal": False}
    )


def plan(parent):
    manifest = read(parent / "manifest.json")
    assert_stopped(parent.parent)
    batches = pending_batches(parent, route_status(manifest["database"], manifest["batches"]))
    folder = parent / f"batch-{batches[0]['ordinal']:04d}"
    return {
        "source_database": manifest["database"],
        "parent_manifest_sha256": digest(parent / "manifest.json"),
        "batches": batches,
        "pending_routes": sum(len(b["route_event_ids"]) for b in batches),
        "diagnosis": failure_summary(folder) if folder.exists() else None,
        "durable_recovery": durable_recovery(manifest["database"], batches[0]),
        "launch_authorized": False,
    }


def gate(repo, receipt):
    before = hashes(repo)
    started = time.monotonic()
    result = subprocess.run(["make", "test-assimilation-gate"], cwd=repo, check=False)
    passed = result.returncode == 0 and before == hashes(repo)
    write(
        receipt,
        {
            "passed": passed,
            "runtime_file_hashes": before,
            "wall_seconds": time.monotonic() - started,
            "live_provider_calls": 0,
        },
    )
    if not passed:
        raise RuntimeError("qualification_gate_failed_or_code_changed")


def prepare(
    parent,
    destination,
    database,
    repo,
    gate_receipt,
    *,
    replay=None,
    first_batch_call_cap=1,
    through_batch=None,
):
    if destination.parent.resolve() != parent.parent.resolve() or destination.exists():
        raise ValueError("new_bundle_must_be_a_new_sibling")
    if first_batch_call_cap not in (0, 1):
        raise ValueError("physical call cap must be zero or one")
    with exclusive(parent.parent):
        status = subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=repo, text=True
        )
        if status.strip():
            raise RuntimeError("commit_changes_before_freezing_runtime")
        proof = read(gate_receipt)
        current = hashes(repo)
        if not proof["passed"] or proof["runtime_file_hashes"] != current:
            raise RuntimeError("proof_does_not_match_current_runtime")
        # Untracked source must not silently enter a supposedly committed runtime.
        tracked = set(
            subprocess.check_output(["git", "ls-files"], cwd=repo, text=True).splitlines()
        )
        if not set(current) <= tracked:
            raise RuntimeError("untracked_runtime_file")
        preparation = plan(parent)
        if through_batch is not None and through_batch not in [
            b["ordinal"] for b in preparation["batches"]
        ]:
            raise ValueError("stop_batch_not_in_frozen_plan")
        source = preparation["source_database"]
        with psycopg.connect(dbname="postgres", autocommit=True) as admin:
            if admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone():
                raise RuntimeError("destination_database_already_exists")
            size = admin.execute("SELECT pg_database_size(%s)", (source,)).fetchone()[0]
            data_dir = Path(admin.execute("SHOW data_directory").fetchone()[0])
            required = int(size * 1.2) + 512 * 1024 * 1024
            if (
                shutil.disk_usage(data_dir).free < required
                or shutil.disk_usage(destination.parent).free < required
            ):
                raise RuntimeError("insufficient_clone_disk_space")
            first = preparation["batches"][0]
            diagnosis = preparation["diagnosis"] or {}
            if (
                diagnosis.get("saved_responses")
                and replay is None
                and not preparation["durable_recovery"]["has_proposal"]
            ):
                raise RuntimeError("saved_response_available_select_replay_before_new_call")
            if replay:
                replay = dict(replay)
                request = read(replay.pop("request"))
                replay["request_sha256"] = request_digest(request["prompt"], request["schema"])
                if digest(replay["response"]) != replay["response_sha256"]:
                    raise RuntimeError("saved_response_hash_mismatch")
            destination.mkdir()
            write(destination / "preparation.json", preparation)
            try:
                freeze_runtime(repo, destination / "runtime", current)
                if replay:
                    shutil.copy2(replay["response"], destination / "replay-response.json")
                    replay["response"] = str(destination / "replay-response.json")
                admin.execute(
                    sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                        sql.Identifier(database), sql.Identifier(source)
                    )
                )
                observed = route_status(database, preparation["batches"])
                if set(observed.values()) != {"pending"}:
                    raise RuntimeError("clone_pending_routes_mismatch")
                original = read(parent / "manifest.json")
                manifest = {
                    "head": subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], cwd=repo, text=True
                    ).strip(),
                    "database": database,
                    "source_database": source,
                    "parent_manifest_sha256": preparation["parent_manifest_sha256"],
                    "parent_bundle": str(parent),
                    "configuration": original["configuration"],
                    "batches": preparation["batches"],
                    "runtime_file_hashes": current,
                    "first_batch_call_cap": first_batch_call_cap,
                    "replay": replay,
                    "first_batch": first["ordinal"],
                    "through_batch": through_batch
                    if through_batch is not None
                    else preparation["batches"][-1]["ordinal"],
                }
                write(destination / "manifest.json", manifest)
                write(destination / "gate-acceptance.json", proof)
                write(destination / "progress.json", {"status": "prepared_not_started"})
            except BaseException as error:
                write(
                    destination / "preparation-failure.json",
                    {"type": type(error).__name__, "message": str(error), "preserved": True},
                )
                raise  # Preserve partial clones/receipts for diagnosis; never drop anything.
    return {"bundle": str(destination), "status": "prepared_not_started"}


def launch(bundle):
    with exclusive(bundle.parent):
        assert_stopped(bundle.parent)
        manifest = verify_bundle(bundle)
        if (bundle / "worker.pid").exists() or list(bundle.glob("batch-*")):
            raise RuntimeError("bundle_already_attempted")
        if set(route_status(manifest["database"], manifest["batches"]).values()) != {"pending"}:
            raise RuntimeError("launch_routes_not_pending")
        env = {
            **os.environ,
            "PYTHONPATH": str(bundle / "runtime/src") + os.pathsep + str(bundle / "runtime"),
        }
        with (bundle / "worker.log").open("xb") as log:
            child = subprocess.Popen(
                [sys.executable, "-m", "scripts.alpen_recovery", "supervise", str(bundle)],
                cwd=bundle,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        (bundle / "worker.pid").write_text(str(child.pid) + "\n")
        write(
            bundle / "launch.json",
            {
                "pid": child.pid,
                "unix_time": time.time(),
                "head": manifest["head"],
                "call_cap_per_batch": 1,
            },
        )


def supervise(bundle):
    # Blocking acquisition only here: launcher holds the same lock until PID is recorded.
    with (bundle.parent / ".alpen-worker.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        assert_stopped(bundle.parent)
        child = subprocess.Popen([sys.executable, "-m", "scripts.alpen_worker", str(bundle)])

        def forward(signum, _frame):
            child.send_signal(signum)

        previous = {sig: signal.signal(sig, forward) for sig in (signal.SIGTERM, signal.SIGINT)}
        try:
            exit_code = child.wait()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
        progress = read(bundle / "progress.json")
        if progress.get("status") not in ("failed", "complete"):
            write(
                bundle / "unexpected-exit.json",
                {
                    "exit_code": exit_code,
                    "progress": progress,
                    "recovery": "inspect_before_retry",
                },
            )
            notify_exit(bundle, "unexpected worker exit; inspect before retry")
        append(
            bundle / "supervisor-events.jsonl",
            {"exit_code": exit_code, "event": "worker_reaped"},
        )


def replay_suite(spec_path):
    """Apply saved local edits and compare mechanically; never publish or call providers."""
    from fyralis.providers.native_joint_repair import apply, apply_targets

    results = []
    for case in read(spec_path)["cases"]:
        documents = {}
        for key in ("previous", "repair", "feedback", "expected"):
            artifact = case[key]
            path = (spec_path.parent / artifact["path"]).resolve()
            if digest(path) != artifact["sha256"]:
                raise ValueError(f"replay_receipt_changed: {case['name']} {key}")
            documents[key] = read(path)
        started = time.monotonic()
        patcher = apply_targets if documents["feedback"].get("targets") else apply
        updated = patcher(
            documents["previous"],
            documents["repair"],
            feedback=documents["feedback"],
            readable_evidence=set(case["readable_evidence"]),
        )
        if updated != documents["expected"]:
            raise AssertionError(f"saved_repair_regression: {case['name']}")
        results.append(
            {"name": case["name"], "passed": True, "wall_seconds": time.monotonic() - started}
        )
    if not results:
        raise ValueError("empty_replay_suite")
    return {
        "cases": results,
        "live_provider_calls": 0,
        "boundary": "local_patch_only_no_publication",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("diagnose", "plan", "launch", "supervise"):
        commands.add_parser(name).add_argument("bundle", type=Path)
    p = commands.add_parser("replay")
    p.add_argument("spec", type=Path)
    p = commands.add_parser("gate")
    p.add_argument("--repo", type=Path, default=Path.cwd())
    p.add_argument("--receipt", type=Path, required=True)
    p = commands.add_parser("prepare")
    p.add_argument("parent", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--database", required=True)
    p.add_argument("--repo", type=Path, default=Path.cwd())
    p.add_argument("--gate-receipt", type=Path, required=True)
    p.add_argument("--replay-spec", type=Path)
    p.add_argument("--through-batch", type=int)
    p.add_argument("--first-batch-call-cap", type=int, choices=(0, 1), default=1)
    args = parser.parse_args()
    if args.command == "diagnose":
        progress = read(args.bundle / "progress.json")
        value = failure_summary(args.bundle / f"batch-{progress['batch_ordinal']:04d}")
    elif args.command == "plan":
        value = plan(args.bundle.resolve())
    elif args.command == "gate":
        value = gate(args.repo.resolve(), args.receipt)
    elif args.command == "prepare":
        value = prepare(
            args.parent.resolve(),
            args.destination.resolve(),
            args.database,
            args.repo.resolve(),
            args.gate_receipt,
            replay=read(args.replay_spec) if args.replay_spec else None,
            first_batch_call_cap=args.first_batch_call_cap,
            through_batch=args.through_batch,
        )
    elif args.command == "replay":
        value = replay_suite(args.spec)
    elif args.command == "launch":
        value = launch(args.bundle.resolve())
    else:
        value = supervise(args.bundle.resolve())
    if value is not None:
        print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
