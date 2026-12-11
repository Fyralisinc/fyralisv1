"""A killed worker leaves one committed simulator action on the original Goal."""

import json
import multiprocessing
import os
import signal
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta

from fyralis.product.work_assignments import read_assignment
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.retrieval.conftest import commit_evidence
from tests.support.goal_work_loop import APPLY, advance_until, install_world

# Each fixture tick may open many independent PostgreSQL connections.
# The watchdog bounds a stuck child without turning the crash proof into a latency test.
WORKER_MILESTONE_TIMEOUT = 90


@contextmanager
def worker_process(function):
    # Both workers inherit only the parent fixture and its factory for new connections.
    context = multiprocessing.get_context("fork")
    parent, child = context.Pipe()
    process = context.Process(target=function, args=(child,))
    process.start()
    child.close()
    try:
        yield process, parent
    finally:
        if process.is_alive():
            process.kill()
        process.join(timeout=5)
        parent.close()
        process.close()


def test_committed_simulator_action_survives_worker_process_kill(
    goal_company,
    connection_factory,
    tmp_path,
    record_property,
):
    runtime, host, viewer, goal, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
    )
    executing = advance_until(service, viewer, initial.pursuit_id, "execute")
    assert executing.phase == "execute" and executing.work_id is not None
    assert json.loads(effects.read_text()) == {}
    before = read_assignment(service, viewer, initial.pursuit_id)
    assert before.observation and before.observation.evidence_ids
    journal = tmp_path / "simulator-writes.jsonl"
    original = host.dispatcher._bindings[APPLY]

    def run_worker(channel, *, interrupt):
        def apply(ctx, args):
            result = original.invoke(ctx, args)
            with effects.open("r+b") as saved:
                os.fsync(saved.fileno())
            with journal.open("a") as log:
                log.write(json.dumps({"work": args.work_id, "action": ctx.command_id}) + "\n")
                log.flush()
                os.fsync(log.fileno())
            if interrupt:
                channel.send(("committed", ctx.command_id))
                # The supervising process kills us at this boundary.
                signal.pause()
            return result

        host.dispatcher._bindings[APPLY] = replace(original, invoke=apply)
        worker = host.worker(
            principal=lambda tenant, actor: (
                viewer if (tenant, actor) == (viewer.tenant_id, viewer.principal_id) else None
            )
        )
        resumed = False
        for _ in range(16):
            worker.run_once(limit=1)
            frame = host.work.read_saved(viewer, executing.work_id)
            if frame.status == "completed":
                channel.send(("completed", frame.request.command_id))
                return
            if not interrupt and not resumed and frame.status == "needs_attention":
                channel.send(("needs_attention", frame.request.command_id))
                assert channel.poll(WORKER_MILESTONE_TIMEOUT) and channel.recv() == "resumed"
                resumed = True
                continue
            assert frame.status in {"queued", "running"}, frame
        raise AssertionError("Native worker did not finish the bounded assignment")

    with worker_process(lambda channel: run_worker(channel, interrupt=True)) as (first, channel):
        assert channel.poll(WORKER_MILESTONE_TIMEOUT), "Worker did not reach the simulator commit"
        stage, action = channel.recv()
        assert stage == "committed"
        with connection_factory() as conn:
            assert conn.execute(
                "SELECT status, acknowledgment_json FROM tool_execution.actions "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(viewer.tenant_id), str(viewer.principal_id), action),
            ).fetchone() == ("submitted", None)
            (lease,) = conn.execute(
                "SELECT lease_until FROM tool_execution.work "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s",
                (str(viewer.tenant_id), str(viewer.principal_id), executing.work_id),
            ).fetchone()
        assert json.loads(effects.read_text()) == {executing.work_id: action}
        first.kill()
        first.join(timeout=5)
        assert first.exitcode == -signal.SIGKILL
        before_pid = first.pid

    assert lease > host.clock.now()
    host.clock._instant = lease + timedelta(microseconds=1)
    with worker_process(lambda channel: run_worker(channel, interrupt=False)) as (second, channel):
        assert second.pid != before_pid
        assert channel.poll(WORKER_MILESTONE_TIMEOUT), (
            "Replacement worker did not recover the original assignment"
        )
        stage, work_id = channel.recv()
        if stage == "needs_attention":
            assert work_id == executing.work_id
            held = host.work.read_saved(viewer, work_id)
            assert held.pending is not None and held.pending.command_id == action
            assert held.results[-1].status == "uncertain"
            host.work.control(
                viewer,
                work_id,
                command_id="resume-crashed-work",
                expected_version=held.version,
                kind="resume",
            )
            pursuit = service.read_pursuit(viewer, initial.pursuit_id)
            if pursuit.status == "needs_attention":
                service.control_pursuit(
                    viewer,
                    initial.pursuit_id,
                    command_id="resume-crashed-pursuit",
                    expected_version=pursuit.version,
                    kind="resume",
                )
            channel.send("resumed")
            assert channel.poll(WORKER_MILESTONE_TIMEOUT), (
                "Replacement worker did not finish after explicit resume"
            )
            stage, work_id = channel.recv()
        assert (stage, work_id) == ("completed", executing.work_id)
        second.join(timeout=5)
        assert second.exitcode == 0
        after_pid = second.pid

    assert [json.loads(line) for line in journal.read_text().splitlines()] == [
        {"work": executing.work_id, "action": action},
    ]
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.action_events "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s ORDER BY version",
            (str(viewer.tenant_id), str(viewer.principal_id), action),
        ).fetchall() == [("prepared",), ("submitted",), ("confirmed",)]

    # This proof controls the measurement handoff to isolate process recovery.
    measurement = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="synthetic-crm",
        item="recovered-measurement",
        content="Synthetic CRM original: conversion=26%; population=100; target exceeded.",
    )
    observed = advance_until(service, viewer, initial.pursuit_id, "observe")
    assert observed.work_id == executing.work_id
    service.supply_pursuit_sources(
        viewer,
        initial.pursuit_id,
        command_id="post-recovery-measurement",
        evidence_ids=(measurement.evidence_id,),
    )
    advance_until(service, viewer, initial.pursuit_id, "close")
    assert service.advance_pursuit(viewer, initial.pursuit_id).status == "achieved"
    reopened = read_assignment(service, viewer, initial.pursuit_id)
    assert reopened.assignment.assignment_id == before.assignment.assignment_id
    assert [job.request.command_id for job in reopened.jobs] == [executing.work_id]
    assert reopened.baseline == before.observation
    assert reopened.observation is not None
    assert str(measurement.evidence_id) in reopened.observation.evidence_ids
    assert runtime.goal_gaps.read_goal(viewer, goal.goal_id).close_reason == "achieved"
    record_property(
        "process_kill",
        json.dumps(
            {
                "assignment": reopened.assignment.assignment_id,
                "work": executing.work_id,
                "action": action,
                "first_worker_pid": before_pid,
                "replacement_worker_pid": after_pid,
                "simulator_writes": 1,
                "baseline_originals": reopened.baseline.evidence_ids,
                "verification_original": str(measurement.evidence_id),
            }
        ),
    )
