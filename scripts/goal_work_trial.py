"""One native driver for bounded synthetic Goal trials.

The caller constructs the ordinary installation and owns the working database. This
module neither creates a model allowance nor reconstructs databases from exports.
A held checkpoint closes egress and requires fresh explicit continuation authority.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.app.decisions import DecisionCommitRequest
from fyralis.execution import WorkNotFound
from scripts.qualify_goal_work_loop import require_goal_loop_proof


class TrialStopped(RuntimeError):
    """A bounded trial stopped with its current native checkpoint preserved."""


def check_work_progress(before, after):
    """Allow one explicit planning correction, then stop identical rejected guidance."""
    if before is None or after is None or after.status == "completed":
        return
    messages = after.messages
    if (
        len(messages) > len(before.messages)
        and len(messages) >= 2
        and messages[-1] == messages[-2]
        and messages[-1].startswith(
            (
                "Plan must use",
                "Invalid work decision.",
                "Persist a current small plan",
                "Choose a step_key",
                "Correct the typed step input:",
                "The current plan is already saved.",
            )
        )
    ):
        raise TrialStopped(
            "Work repeated the same rejection after one permitted correction: " + messages[-1]
        )


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


def _database(connect):
    with connect() as connection:
        name, oid = connection.execute(
            "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    return {"name": name, "oid": oid}


def _cold_read(env, root):
    _, host, principal, _, service, initial, world, _, _ = env
    state = service.read_pursuit(principal, initial.pursuit_id)
    with host.connect() as connection:
        payload = {
            "dsn": connection.info.dsn,
            "principal": principal.model_dump(mode="json"),
            "id": initial.pursuit_id,
            "work_ids": [
                row[0]
                for row in connection.execute(
                    "SELECT work_id FROM tool_execution.work "
                    "WHERE tenant_id=%s AND principal_id=%s",
                    (str(principal.tenant_id), str(principal.principal_id)),
                )
            ],
        }
    payload["work_sha256"] = {
        key: hashlib.sha256(
            host.work.store.read(principal, key).model_dump_json().encode()
        ).hexdigest()
        for key in payload["work_ids"]
    }
    path = root / ".cold-read.json"
    _save(path, payload)
    path.chmod(0o600)
    code = """
import hashlib,json,sys,psycopg
from datetime import UTC,datetime
from fyralis.foundation import PrincipalContext,FrozenClock
from fyralis.execution.goal_pursuit_store import GoalPursuitStore
from fyralis.execution.store import PostgresWorkStore
p=json.load(open(sys.argv[1]))
s=GoalPursuitStore(lambda:psycopg.connect(p["dsn"]),FrozenClock(datetime.now(UTC)))
principal=PrincipalContext.model_validate_json(json.dumps(p["principal"]))
w=PostgresWorkStore(lambda:psycopg.connect(p["dsn"]))
assert all(hashlib.sha256(w.read(principal,i).model_dump_json().encode()).hexdigest() == digest
           for i,digest in p["work_sha256"].items())
print(s.read(principal,p["id"]).model_dump_json())
"""
    before = world.path.read_bytes()
    try:
        result = subprocess.run(
            [sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=30
        )
        if result.returncode or json.loads(result.stdout) != state.model_dump(mode="json"):
            raise TrialStopped("Fresh-process native readback differs: " + result.stderr)
        if world.path.read_bytes() != before:
            raise TrialStopped("Readback changed the synthetic world")
        return True
    finally:
        path.unlink(missing_ok=True)


def preflight_question(answering, request):
    """Build the exact native semantic input without inference or issuance of an answer.

    Use the actual frozen/current QuestionRequest, including its complete source set.
    This does not grant spending authority or qualify the later model's behavior.
    """
    steps = answering.answer_steps(request)
    try:
        return next(steps)
    finally:
        steps.close()


def run_trial(
    env,
    root: Path,
    *,
    write_tool,
    close_egress=lambda: None,
    before_tick=lambda: None,
    resume_authorized=False,
    max_steps=120,
    stop_after_approval=False,
    stop_after_measurement=False,
    owned_database=None,
    participant=None,
    allow_undetermined=False,
):
    """Drive the actual native worker; only simulate exact synthetic owner approvals.

    ``world.publish`` publishes the fixture's independently verified cohort measurement.
    Publication may reuse an unchanged measurement; it does not itself prove a new execution.
    Native effects and supplied measurements retain stable identities across reopening.
    ``before_tick`` must enforce contact authority for a paid caller; use the
    source-bound ``run_authorized_trial`` entry for that case.
    ``allow_undetermined`` is an explicit new-trial stop policy, pinned by the
    checkpoint. It never permits a missing verdict or changes a held trial's policy.
    """
    runtime, host, principal, goal, service, initial, world, bob, _ = env
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "checkpoint.json"
    state = service.read_pursuit(principal, initial.pursuit_id)
    database = _database(host.connect)
    if owned_database is not None and (
        {key: owned_database.get(key) for key in ("name", "oid")} != database
        or owned_database.get("independent_empty_synthetic") is not True
    ):
        close_egress()
        raise PermissionError("Synthetic working-database ownership does not match")
    progress = {
        "version": "goal-work-trial-v1",
        "database": database,
        "owned_database": owned_database,
        "goal_id": str(goal.goal_id),
        "pursuit_id": initial.pursuit_id,
        "world_path": str(world.path.resolve()),
        "metrics": [world.measure()[0]],
        "approvals": [],
        "measurements": {},
        "delivered_measurements": [],
        "already_resumed_work": [],
    }
    if allow_undetermined:
        progress["allow_undetermined"] = True
    if path.exists():
        saved = json.loads(path.read_text())
        if saved.get("allow_undetermined", False) != allow_undetermined:
            close_egress()
            raise PermissionError("A held trial's assessment stop policy cannot change on resume")
        if any(
            saved.get(key) != progress[key]
            for key in ("version", "database", "goal_id", "pursuit_id", "world_path")
        ):
            close_egress()
            raise PermissionError("Foreign native checkpoint")
        if saved.get("world_sha256") != hashlib.sha256(world.path.read_bytes()).hexdigest():
            close_egress()
            raise PermissionError("Synthetic world changed since checkpoint hold; review required")
        if saved["allowance"] != state.allowance.model_dump(mode="json"):
            close_egress()
            raise PermissionError("Native allowance changed since checkpoint hold")
        if saved["status"] != "achieved" and not resume_authorized:
            close_egress()
            raise PermissionError("Held checkpoint requires explicit continuation authority")
        progress = saved

    def issued_work(current):
        if current.work_id is None:
            return None
        try:
            return host.work.store.read(principal, current.work_id)
        except WorkNotFound:
            if current.phase == "handoff":
                return None  # A native launch identity precedes actual Work issuance.
            raise

    def save(status, error=None):
        current = service.read_pursuit(principal, initial.pursuit_id)
        work = issued_work(current)
        progress.update(
            status=status,
            allowance=current.allowance.model_dump(mode="json"),
            pursuit=current.model_dump(mode="json"),
            pending_work=work.model_dump(mode="json") if work else None,
            world_sha256=hashlib.sha256(world.path.read_bytes()).hexdigest(),
            error=error,
            egress="closed" if status != "running" else "caller-controlled",
        )
        _save(path, progress)

    worker = host.worker(principal=lambda *args: principal)
    try:
        for _ in range(max_steps):
            state = service.read_pursuit(principal, initial.pursuit_id)
            save("running")
            if state.status == "achieved":
                if runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason != "achieved":
                    raise TrialStopped("Pursuit lacks canonical achieved Goal closure")
                cold_read = _cold_read(env, root)
                progress["cold_read"] = cold_read
                try:
                    close_egress()
                finally:
                    save("achieved")
                return {
                    "metrics": progress["metrics"],
                    "approvals": len(progress["approvals"]),
                    "cold_read": cold_read,
                    "pursuit_id": state.pursuit_id,
                    "already_resumed_work": progress["already_resumed_work"],
                }
            if state.status in {"paused", "cancelled"}:
                raise TrialStopped("Native human pause/cancellation remains protected")
            if state.allowance.unsettled:
                raise TrialStopped("Unknown contact remains unsettled")
            if state.status == "needs_attention":
                target = service.reply_target(principal, state.pursuit_id)
                if (
                    target is None
                    or participant is None
                    or participant("goal_reply", target) is not True
                ):
                    raise TrialStopped("Fail-fast unresolved stop: " + str(state.message))
                if service.read_pursuit(principal, state.pursuit_id).version == state.version:
                    raise TrialStopped("Participant did not deliver its native Goal answer")
                continue
            if state.allowance.deadline <= host.clock.now():
                raise TrialStopped("Original execution deadline exhausted")
            if state.status == "waiting":
                if state.wait_reason != "work":
                    committed_choice = (
                        state.wait_reason == "owner_choice"
                        and state.destination_id
                        and runtime.decision_service.get(principal, state.destination_id).status
                        == "committed"
                    )
                    if not committed_choice and (
                        participant is None or participant(state.wait_reason, state) is not True
                    ):
                        raise TrialStopped("Unresolved external wait: " + str(state.wait_reason))
                    before_tick()
                    worker.run_once(limit=8)
                    continue
                frame = host.work.store.read(principal, state.work_id)
                # Work and pursuit are separate durable records. The current Work
                # may already have cleared the approval wait before pursuit wakes.
                if frame.wait and frame.wait.native_decision_id:
                    decision = runtime.decision_service.get(
                        principal, frame.wait.native_decision_id
                    )
                    if decision.status != "committed":
                        response = (
                            participant("company_decision", decision) if participant else None
                        )
                        if response is False:
                            raise TrialStopped("Synthetic company approval is withheld")
                        if response is None:
                            runtime.decision_service.commit(
                                principal,
                                decision.decision_id,
                                DecisionCommitRequest(
                                    command_id="approve:" + decision.decision_id,
                                    expected_version=decision.version,
                                    chosen_option_id="approve",
                                ),
                                actor_object_id=bob.object_id,
                            )
                        if (
                            runtime.decision_service.get(principal, decision.decision_id).status
                            != "committed"
                        ):
                            raise TrialStopped(
                                "Participant did not commit its native company choice"
                            )
                        committed = runtime.decision_service.get(principal, decision.decision_id)
                        choices = (
                            progress["approvals"]
                            if committed.chosen_option_id == "approve"
                            else progress.setdefault("revisions", [])
                        )
                        if decision.decision_id not in choices:
                            choices.append(decision.decision_id)
                        save("running")
                        if stop_after_approval and committed.chosen_option_id == "approve":
                            raise TrialStopped(
                                "Intentional checkpoint after exact synthetic approval"
                            )
                elif frame.wait is not None and frame.status == "waiting":
                    kind = (
                        "requester_decision"
                        if frame.wait.decision
                        else (
                            "clarification"
                            if frame.wait.reason == "human_decision"
                            else "external_event"
                        )
                    )
                    if participant is None or participant(kind, frame) is not True:
                        raise TrialStopped(
                            "Current native " + kind + " has no synthetic participant answer"
                        )
                    if host.work.store.read(principal, state.work_id).version == frame.version:
                        raise TrialStopped(
                            "Participant did not deliver its native Work answer/event"
                        )
                elif frame.status in {"queued", "running", "completed"}:
                    if state.work_id not in progress["already_resumed_work"]:
                        progress["already_resumed_work"].append(state.work_id)
                else:
                    raise TrialStopped("Work is waiting without a supported native approval")
            if state.phase in {"select", "close"}:
                assessment = runtime.goal_gaps._store.get_assessment(principal, state.assessment_id)
                verdict = assessment.released.answer.goal_gap.achievement
                if verdict is None or (verdict.status == "undetermined" and not allow_undetermined):
                    raise TrialStopped("Fresh incomplete assessment")
            if state.phase == "observe" and state.work_id:
                frame = host.work.read(principal, state.work_id)
                if frame.status != "completed":
                    raise TrialStopped("Observation before native Work completion")
                if any(result.tool == write_tool for result in frame.results):
                    if state.work_id not in progress["measurements"]:
                        measurement = world.publish(host.clock)
                        progress["measurements"][state.work_id] = str(measurement.evidence_id)
                        progress["metrics"].append(world.measure()[0])
                        save("running")
                    if state.work_id not in progress["delivered_measurements"]:
                        service.supply_pursuit_sources(
                            principal,
                            state.pursuit_id,
                            command_id="measured:" + state.work_id,
                            evidence_ids=(progress["measurements"][state.work_id],),
                        )
                        progress["delivered_measurements"].append(state.work_id)
                        save("running")
                        if stop_after_measurement:
                            raise TrialStopped(
                                "Intentional checkpoint after independent measurement"
                            )
            prior_work = issued_work(state)
            before_tick()
            worker.run_once(limit=8)
            state = service.read_pursuit(principal, initial.pursuit_id)
            frame = issued_work(state)
            check_work_progress(prior_work, frame)
            if frame is not None and any(result.status != "completed" for result in frame.results):
                raise TrialStopped("Failed or uncertain native action")
        raise TrialStopped("Bounded phase count exhausted")
    except BaseException as error:
        try:
            close_egress()
        finally:
            save("held", {"type": type(error).__name__, "message": str(error)})
        raise


def run_authorized_trial(env, root, *, proof, authorize_contact, **kwargs):
    """Paid entry shares exactly the native-tested driver, with no implicit allowance."""

    def admitted():
        require_goal_loop_proof(Path(proof))
        authorize_contact()

    # Reject before constructing a worker. The adapters also gate every physical
    # contact; a proof never supplies authorization or resumes a paused native job.
    try:
        admitted()
    except BaseException:
        kwargs.get("close_egress", lambda: None)()
        raise
    return run_trial(env, root, before_tick=admitted, **kwargs)


def retire_checkpoint(root: Path, *, admin_dsn: str, explicitly_disposed=False):
    """Retire one owned working database only after terminal readback or disposition."""
    path = Path(root) / "checkpoint.json"
    checkpoint = json.loads(path.read_text())
    if not explicitly_disposed and (
        checkpoint["status"] != "achieved" or checkpoint.get("cold_read") is not True
    ):
        raise PermissionError("Unfinished checkpoint has current working use")
    database = checkpoint["database"]
    owned = checkpoint.get("owned_database")
    if (
        not owned
        or owned.get("independent_empty_synthetic") is not True
        or {key: owned.get(key) for key in ("name", "oid")} != database
    ):
        raise PermissionError("No matching owned synthetic database receipt")
    with psycopg.connect(admin_dsn, autocommit=True) as connection:
        if connection.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database["name"],)
        ).fetchone() != (database["oid"],):
            raise PermissionError("Owned database identity changed")
        if connection.execute(
            "SELECT pid FROM pg_stat_activity WHERE datname=%s", (database["name"],)
        ).fetchall():
            raise PermissionError("Owned database still has active consumers")
        connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database["name"])))
        if (
            connection.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (database["name"],)
            ).fetchone()
            is not None
        ):
            raise RuntimeError("Owned database retirement not confirmed")
    checkpoint["database_retired"] = True
    _save(path, checkpoint)
